"""
File Watcher Uploader TVI - Monitoriza pasta, agrupa ficheiros, checksum e upload para FTP
Com Modo de Teste para guardar no Desktop em vez de enviar para FTP
"""

import os
import sys
import json
import time
import hashlib
import zipfile
import threading
import logging
from pathlib import Path
from datetime import datetime
from queue import Queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import winreg
import pystray
from PIL import Image, ImageDraw


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(os.getenv('APPDATA'), 'FileWatcherUploader', 'app.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class Config:
    """Configuration management"""

    CONFIG_DIR = os.path.join(os.getenv('APPDATA'), 'FileWatcherUploader')
    CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')

    DEFAULT_CONFIG = {
        'watch_folder': r'C:\Watched',
        'ftp_host': 'ftp.example.com',
        'ftp_port': 21,
        'ftp_user': 'username',
        'ftp_password': 'password',
        'ftp_use_ssl': False,
        'ftp_remote_path': '/uploads',
        'min_files_per_batch': 2,
        'check_interval': 5,
        'max_retries': 5,
        'retry_delay': 30,
        'start_with_windows': True,
        'test_mode': False,
        'test_output_folder': os.path.join(os.path.expanduser('~'), 'Desktop', 'FTP_Test_Output')
    }

    @staticmethod
    def ensure_dir():
        """Ensure config directory exists"""
        os.makedirs(Config.CONFIG_DIR, exist_ok=True)

    @staticmethod
    def load():
        """Load configuration from file"""
        Config.ensure_dir()
        if os.path.exists(Config.CONFIG_FILE):
            try:
                with open(Config.CONFIG_FILE, 'r') as f:
                    config = json.load(f)
                    # Merge with defaults to add any new keys
                    return {**Config.DEFAULT_CONFIG, **config}
            except Exception as e:
                logger.error(f"Error loading config: {e}")
        return Config.DEFAULT_CONFIG.copy()

    @staticmethod
    def save(config):
        """Save configuration to file"""
        Config.ensure_dir()
        try:
            with open(Config.CONFIG_FILE, 'w') as f:
                json.dump(config, f, indent=4)
            logger.info("Configuration saved")
            return True
        except Exception as e:
            logger.error(f"Error saving config: {e}")
            return False


class StartupManager:
    """Manage Windows startup registry"""

    APP_NAME = "FileWatcherUploader"

    @staticmethod
    def set_startup(enabled):
        """Enable or disable startup with Windows"""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Run',
                0,
                winreg.KEY_SET_VALUE
            )

            if enabled:
                exe_path = sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(__file__)
                winreg.SetValueEx(key, StartupManager.APP_NAME, 0, winreg.REG_SZ, exe_path)
                logger.info("Added to Windows startup")
            else:
                try:
                    winreg.DeleteValue(key, StartupManager.APP_NAME)
                    logger.info("Removed from Windows startup")
                except FileNotFoundError:
                    pass

            winreg.CloseKey(key)
            return True
        except Exception as e:
            logger.error(f"Error setting startup: {e}")
            return False

    @staticmethod
    def is_startup_enabled():
        """Check if startup is enabled"""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Run',
                0,
                winreg.KEY_READ
            )
            try:
                winreg.QueryValueEx(key, StartupManager.APP_NAME)
                winreg.CloseKey(key)
                return True
            except FileNotFoundError:
                winreg.CloseKey(key)
                return False
        except Exception:
            return False


class FileUploader:
    """Handle FTP uploads with chunked transfer and retry logic"""

    def __init__(self, config):
        self.config = config
        self.max_retries = config.get('max_retries', 5)
        self.retry_delay = config.get('retry_delay', 30)

    def upload_file(self, local_path, remote_path):
        """Upload file to FTP server with retry logic"""
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.info(f"Upload attempt {attempt}/{self.max_retries}: {local_path}")

                # Import here to avoid issues if not installed
                from ftplib import FTP, FTP_TLS

                # Connect to FTP
                if self.config['ftp_use_ssl']:
                    ftp = FTP_TLS()
                else:
                    ftp = FTP()

                ftp.connect(self.config['ftp_host'], self.config['ftp_port'])
                ftp.login(self.config['ftp_user'], self.config['ftp_password'])

                if self.config['ftp_use_ssl']:
                    ftp.prot_p()

                # Create remote directory if needed
                remote_dir = os.path.dirname(remote_path).replace('\\', '/')
                if remote_dir:
                    self._ensure_remote_dir(ftp, remote_dir)

                # Upload file in binary mode with chunked transfer
                remote_filename = os.path.basename(remote_path)
                with open(local_path, 'rb') as f:
                    ftp.storbinary(f'STOR {remote_filename}', f, blocksize=8192)

                ftp.quit()
                logger.info(f"Upload successful: {local_path}")
                return True

            except Exception as e:
                logger.error(f"Upload attempt {attempt} failed: {e}")
                if attempt < self.max_retries:
                    logger.info(f"Retrying in {self.retry_delay} seconds...")
                    time.sleep(self.retry_delay)
                else:
                    logger.error(f"Upload failed after {self.max_retries} attempts")
                    return False

    def _ensure_remote_dir(self, ftp, remote_dir):
        """Create remote directory if it doesn't exist"""
        parts = remote_dir.strip('/').split('/')
        current = ''
        for part in parts:
            current += '/' + part
            try:
                ftp.cwd(current)
            except:
                try:
                    ftp.mkd(current)
                    ftp.cwd(current)
                except:
                    pass


class WatchService:
    """Core service to watch folder, batch files, and upload"""

    def __init__(self, config, status_callback=None):
        self.config = config
        self.status_callback = status_callback
        self.running = False
        self.watch_thread = None
        self.pending_files = []
        self.lock = threading.Lock()
        self.uploader = FileUploader(config)

    def start(self):
        """Start the watch service"""
        if self.running:
            logger.warning("Service already running")
            return

        # Ensure watch folder exists
        os.makedirs(self.config['watch_folder'], exist_ok=True)

        # Ensure test output folder exists if in test mode
        if self.config['test_mode']:
            os.makedirs(self.config['test_output_folder'], exist_ok=True)
            logger.info(f"TEST MODE: Files will be saved to {self.config['test_output_folder']}")

        self.running = True
        self.watch_thread = threading.Thread(target=self._watch_loop, daemon=True)
        self.watch_thread.start()
        logger.info(f"Watch service started on: {self.config['watch_folder']}")
        self._update_status("A correr - A monitorizar pasta")

    def stop(self):
        """Stop the watch service"""
        self.running = False
        if self.watch_thread:
            self.watch_thread.join(timeout=5)
        logger.info("Watch service stopped")
        self._update_status("Parado")

    def _watch_loop(self):
        """Main watch loop"""
        check_interval = self.config.get('check_interval', 5)
        while self.running:
            try:
                self._check_folder()
                time.sleep(check_interval)
            except Exception as e:
                logger.error(f"Error in watch loop: {e}")
                time.sleep(10)

    def _check_folder(self):
        """Check folder for new files and process batches"""
        watch_path = Path(self.config['watch_folder'])

        # Get all files in watch folder (excluding zips and temp files)
        files = [
            f for f in watch_path.iterdir()
            if f.is_file() and f.suffix.lower() != '.zip' and not f.name.startswith('.')
        ]

        # Check if files are stable (not being written to)
        stable_files = []
        for f in files:
            try:
                # Check if file size is stable
                size1 = f.stat().st_size
                time.sleep(0.5)
                size2 = f.stat().st_size
                if size1 == size2 and size1 > 0:
                    stable_files.append(f)
            except Exception as e:
                logger.debug(f"File not ready: {f.name} - {e}")

        # Process batch if we have enough files
        if len(stable_files) >= self.config['min_files_per_batch']:
            self._process_batch(stable_files[:self.config['min_files_per_batch']])

    def _process_batch(self, files):
        """Create ZIP with checksums and upload"""
        try:
            # Generate batch name
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            batch_name = f"batch_{timestamp}.zip"
            temp_zip = os.path.join(self.config['watch_folder'], batch_name)

            logger.info(f"Creating batch: {batch_name} with {len(files)} files")
            self._update_status(f"A criar batch com {len(files)} ficheiros...")

            # Create ZIP with checksums
            checksums = {}
            with zipfile.ZipFile(temp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
                for file_path in files:
                    # Calculate checksum
                    checksum = self._calculate_checksum(file_path)
                    checksums[file_path.name] = checksum

                    # Add to ZIP
                    zf.write(file_path, file_path.name)
                    logger.info(f"Added to batch: {file_path.name} (SHA256: {checksum})")

                # Add checksums file
                checksums_content = '\n'.join([f"{name}: {hash}" for name, hash in checksums.items()])
                zf.writestr('checksums.txt', checksums_content)

            logger.info(f"Batch created: {temp_zip}")

            # Upload or copy to test folder
            if self.config['test_mode']:
                # TEST MODE: Copy to Desktop test folder
                test_output = os.path.join(self.config['test_output_folder'], batch_name)
                import shutil
                shutil.copy2(temp_zip, test_output)
                logger.info(f"TEST MODE: Batch saved to {test_output}")
                self._update_status(f"TESTE: {batch_name} guardado no Desktop")
                success = True
            else:
                # NORMAL MODE: Upload to FTP
                self._update_status(f"A enviar {batch_name}...")
                remote_path = f"{self.config['ftp_remote_path']}/{batch_name}"
                success = self.uploader.upload_file(temp_zip, remote_path)

            if success:
                # Delete original files and temp zip
                for file_path in files:
                    try:
                        file_path.unlink()
                        logger.info(f"Deleted source file: {file_path.name}")
                    except Exception as e:
                        logger.error(f"Error deleting {file_path.name}: {e}")

                try:
                    os.remove(temp_zip)
                except:
                    pass

                mode_str = "TESTE - guardado no Desktop" if self.config['test_mode'] else "enviado com sucesso"
                self._update_status(f"Batch {mode_str}")
            else:
                self._update_status("Falha no envio - vai tentar novamente")

        except Exception as e:
            logger.error(f"Error processing batch: {e}")
            self._update_status(f"Erro: {str(e)}")

    def _calculate_checksum(self, file_path):
        """Calculate SHA256 checksum of file"""
        sha256 = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _update_status(self, message):
        """Update status via callback"""
        if self.status_callback:
            self.status_callback(message)


class MainWindow:
    """Main application window"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("File Watcher Uploader - TVI")
        self.root.geometry("700x750")
        self.root.resizable(True, True)  # Now resizable
        self.root.minsize(600, 650)  # Minimum size

        # Set window icon
        self.tray_icon = None
        self.icon_image = None
        try:
            icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logo.png')
            if os.path.exists(icon_path):
                from PIL import ImageTk
                self.icon_image = Image.open(icon_path)
                photo = ImageTk.PhotoImage(self.icon_image)
                self.root.iconphoto(True, photo)
        except:
            pass  # If logo not found or PIL not available, skip

        self.config = Config.load()
        self.service = None

        # Handle window close event (minimize to tray)
        self.root.protocol('WM_DELETE_WINDOW', self._on_closing)

        self._create_widgets()
        self._load_config_to_ui()
        self._setup_tray_icon()

        # Auto-start service if configured
        if self.config.get('start_with_windows', True):
            self.root.after(1000, self._start_service)

    def _create_widgets(self):
        """Create UI widgets"""
        # Main frame with padding
        main_frame = ttk.Frame(self.root, padding="15")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        row = 0

        # === HEADER WITH LOGO ===


        # Title
        title = ttk.Label(main_frame, text="File Watcher Uploader - TVI", font=('Arial', 12, 'bold'))
        title.grid(row=row, column=0, columnspan=3, pady=(0, 15))
        row += 1

        # === PASTA MONITORIZADA ===
        folder_frame = ttk.LabelFrame(main_frame, text="📁 Pasta Monitorizada", padding="10")
        folder_frame.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        row += 1

        ttk.Label(folder_frame, text="Pasta a vigiar:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.watch_folder_var = tk.StringVar()
        ttk.Entry(folder_frame, textvariable=self.watch_folder_var, width=55).grid(row=0, column=1, pady=5, padx=5)
        ttk.Button(folder_frame, text="Procurar...", command=self._browse_folder).grid(row=0, column=2, padx=5)

        # === MODO DE TESTE ===
        test_frame = ttk.LabelFrame(main_frame, text="🧪 Modo de Teste", padding="10")
        test_frame.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        row += 1

        self.test_mode_var = tk.BooleanVar()
        test_check = ttk.Checkbutton(
            test_frame,
            text="✓ Activar Modo de Teste (guarda no Desktop em vez de enviar para FTP)",
            variable=self.test_mode_var,
            command=self._toggle_test_mode
        )
        test_check.grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=5)

        ttk.Label(test_frame, text="Pasta de saída:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.test_output_var = tk.StringVar()
        self.test_output_entry = ttk.Entry(test_frame, textvariable=self.test_output_var, width=55)
        self.test_output_entry.grid(row=1, column=1, pady=5, padx=5)
        self.test_browse_btn = ttk.Button(test_frame, text="Procurar...", command=self._browse_test_folder)
        self.test_browse_btn.grid(row=1, column=2, padx=5)

        # === CONFIGURAÇÕES FTP ===
        ftp_frame = ttk.LabelFrame(main_frame, text="🌐 Configurações FTP", padding="10")
        ftp_frame.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        row += 1

        ttk.Label(ftp_frame, text="Servidor:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.ftp_host_var = tk.StringVar()
        ttk.Entry(ftp_frame, textvariable=self.ftp_host_var, width=45).grid(row=0, column=1, pady=5, sticky=tk.W, columnspan=2)

        ttk.Label(ftp_frame, text="Porta:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.ftp_port_var = tk.IntVar()
        ttk.Entry(ftp_frame, textvariable=self.ftp_port_var, width=15).grid(row=1, column=1, pady=5, sticky=tk.W)

        ttk.Label(ftp_frame, text="Utilizador:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.ftp_user_var = tk.StringVar()
        ttk.Entry(ftp_frame, textvariable=self.ftp_user_var, width=45).grid(row=2, column=1, pady=5, sticky=tk.W, columnspan=2)

        ttk.Label(ftp_frame, text="Password:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.ftp_pass_var = tk.StringVar()
        ttk.Entry(ftp_frame, textvariable=self.ftp_pass_var, width=45, show="•").grid(row=3, column=1, pady=5, sticky=tk.W, columnspan=2)

        ttk.Label(ftp_frame, text="Caminho remoto:").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.ftp_remote_var = tk.StringVar()
        ttk.Entry(ftp_frame, textvariable=self.ftp_remote_var, width=45).grid(row=4, column=1, pady=5, sticky=tk.W, columnspan=2)

        self.ftp_ssl_var = tk.BooleanVar()
        ttk.Checkbutton(ftp_frame, text="Usar SSL/TLS", variable=self.ftp_ssl_var).grid(row=5, column=1, sticky=tk.W, pady=5)

        # === CONFIGURAÇÕES AVANÇADAS ===
        advanced_frame = ttk.LabelFrame(main_frame, text="⚙️ Configurações Avançadas", padding="10")
        advanced_frame.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        row += 1

        ttk.Label(advanced_frame, text="Ficheiros mínimos por batch:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.min_files_var = tk.IntVar()
        ttk.Spinbox(advanced_frame, from_=1, to=10, textvariable=self.min_files_var, width=10).grid(row=0, column=1, pady=5, sticky=tk.W)
        ttk.Label(advanced_frame, text="ficheiros").grid(row=0, column=2, sticky=tk.W, padx=(5, 0))

        ttk.Label(advanced_frame, text="Intervalo de verificação:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.check_interval_var = tk.IntVar()
        ttk.Spinbox(advanced_frame, from_=1, to=60, textvariable=self.check_interval_var, width=10).grid(row=1, column=1, pady=5, sticky=tk.W)
        ttk.Label(advanced_frame, text="segundos").grid(row=1, column=2, sticky=tk.W, padx=(5, 0))

        ttk.Label(advanced_frame, text="Tentativas máximas:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.max_retries_var = tk.IntVar()
        ttk.Spinbox(advanced_frame, from_=1, to=20, textvariable=self.max_retries_var, width=10).grid(row=2, column=1, pady=5, sticky=tk.W)
        ttk.Label(advanced_frame, text="tentativas").grid(row=2, column=2, sticky=tk.W, padx=(5, 0))

        ttk.Label(advanced_frame, text="Intervalo entre tentativas:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.retry_delay_var = tk.IntVar()
        ttk.Spinbox(advanced_frame, from_=5, to=300, increment=5, textvariable=self.retry_delay_var, width=10).grid(row=3, column=1, pady=5, sticky=tk.W)
        ttk.Label(advanced_frame, text="segundos").grid(row=3, column=2, sticky=tk.W, padx=(5, 0))

        # === OPÇÕES GERAIS ===
        self.startup_var = tk.BooleanVar()
        ttk.Checkbutton(main_frame, text="Iniciar automaticamente com o Windows", variable=self.startup_var).grid(row=row, column=0, columnspan=3, sticky=tk.W, pady=5)
        row += 1

        # === BOTÕES DE CONTROLO ===
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=row, column=0, columnspan=3, pady=15)
        row += 1

        self.start_btn = ttk.Button(button_frame, text="▶ Iniciar Serviço", command=self._start_service, width=20)
        self.start_btn.grid(row=0, column=0, padx=5)

        self.stop_btn = ttk.Button(button_frame, text="⏸ Parar Serviço", command=self._stop_service, state=tk.DISABLED, width=20)
        self.stop_btn.grid(row=0, column=1, padx=5)

        ttk.Button(button_frame, text="💾 Guardar Configuração", command=self._save_config, width=20).grid(row=0, column=2, padx=5)

        # === STATUS ===
        status_frame = ttk.Frame(main_frame)
        status_frame.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(10, 0))

        ttk.Label(status_frame, text="Estado:", font=('Arial', 9, 'bold')).pack(side=tk.LEFT)
        self.status_var = tk.StringVar(value="Parado")
        status_label = ttk.Label(status_frame, textvariable=self.status_var, foreground="#0066cc", font=('Arial', 9))
        status_label.pack(side=tk.LEFT, padx=(5, 0))

    def _toggle_test_mode(self):
        """Enable/disable test folder options based on test mode"""
        if self.test_mode_var.get():
            self.test_output_entry.config(state=tk.NORMAL)
            self.test_browse_btn.config(state=tk.NORMAL)
        else:
            self.test_output_entry.config(state=tk.DISABLED)
            self.test_browse_btn.config(state=tk.DISABLED)

    def _browse_folder(self):
        """Browse for watch folder"""
        folder = filedialog.askdirectory()
        if folder:
            self.watch_folder_var.set(folder)

    def _browse_test_folder(self):
        """Browse for test output folder"""
        folder = filedialog.askdirectory()
        if folder:
            self.test_output_var.set(folder)

    def _load_config_to_ui(self):
        """Load configuration to UI"""
        self.watch_folder_var.set(self.config['watch_folder'])
        self.ftp_host_var.set(self.config['ftp_host'])
        self.ftp_port_var.set(self.config['ftp_port'])
        self.ftp_user_var.set(self.config['ftp_user'])
        self.ftp_pass_var.set(self.config['ftp_password'])
        self.ftp_remote_var.set(self.config['ftp_remote_path'])
        self.ftp_ssl_var.set(self.config['ftp_use_ssl'])
        self.startup_var.set(self.config['start_with_windows'])
        self.test_mode_var.set(self.config.get('test_mode', False))
        self.test_output_var.set(self.config.get('test_output_folder', ''))
        self.min_files_var.set(self.config.get('min_files_per_batch', 2))
        self.check_interval_var.set(self.config.get('check_interval', 5))
        self.max_retries_var.set(self.config.get('max_retries', 5))
        self.retry_delay_var.set(self.config.get('retry_delay', 30))
        self._toggle_test_mode()

    def _save_config(self):
        """Save configuration"""
        self.config['watch_folder'] = self.watch_folder_var.get()
        self.config['ftp_host'] = self.ftp_host_var.get()
        self.config['ftp_port'] = self.ftp_port_var.get()
        self.config['ftp_user'] = self.ftp_user_var.get()
        self.config['ftp_password'] = self.ftp_pass_var.get()
        self.config['ftp_remote_path'] = self.ftp_remote_var.get()
        self.config['ftp_use_ssl'] = self.ftp_ssl_var.get()
        self.config['start_with_windows'] = self.startup_var.get()
        self.config['test_mode'] = self.test_mode_var.get()
        self.config['test_output_folder'] = self.test_output_var.get()
        self.config['min_files_per_batch'] = self.min_files_var.get()
        self.config['check_interval'] = self.check_interval_var.get()
        self.config['max_retries'] = self.max_retries_var.get()
        self.config['retry_delay'] = self.retry_delay_var.get()

        if Config.save(self.config):
            StartupManager.set_startup(self.config['start_with_windows'])
            messagebox.showinfo("Sucesso", "Configuração guardada com sucesso!")
        else:
            messagebox.showerror("Erro", "Falha ao guardar configuração")

    def _start_service(self):
        """Start watch service"""
        # Save config first
        self._save_config()

        # Start service
        self.service = WatchService(self.config, self._update_status)
        self.service.start()

        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

    def _stop_service(self):
        """Stop watch service"""
        if self.service:
            self.service.stop()

        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.status_var.set("Parado")

    def _update_status(self, message):
        """Update status label"""
        self.status_var.set(message)

    def _setup_tray_icon(self):
        """Setup system tray icon"""
        try:
            # Create or load icon image
            if self.icon_image:
                icon_img = self.icon_image.resize((64, 64), Image.Resampling.LANCZOS)
            else:
                # Create a simple icon if logo not available
                icon_img = Image.new('RGB', (64, 64), color='#0066cc')
                draw = ImageDraw.Draw(icon_img)
                draw.text((10, 20), "TVI", fill='white')

            # Create menu
            menu = pystray.Menu(
                pystray.MenuItem('Mostrar', self._show_window, default=True),
                pystray.MenuItem('Iniciar Serviço', self._tray_start_service, enabled=lambda item: not self.service or not self.service.running),
                pystray.MenuItem('Parar Serviço', self._tray_stop_service, enabled=lambda item: self.service and self.service.running),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Sair', self._quit_app)
            )

            # Create tray icon
            self.tray_icon = pystray.Icon("TVI_FileWatcher", icon_img, "File Watcher TVI", menu)

            # Run icon in separate thread
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception as e:
            logger.error(f"Failed to create tray icon: {e}")

    def _on_closing(self):
        """Handle window close - minimize to tray"""
        self.root.withdraw()  # Hide window
        if self.tray_icon:
            self.tray_icon.notify("File Watcher TVI continua a correr em segundo plano", "Minimizado para a bandeja")

    def _show_window(self, icon=None, item=None):
        """Show window from tray"""
        self.root.deiconify()  # Show window
        self.root.lift()  # Bring to front
        self.root.focus_force()  # Give focus

    def _tray_start_service(self, icon=None, item=None):
        """Start service from tray"""
        self.root.after(0, self._start_service)

    def _tray_stop_service(self, icon=None, item=None):
        """Stop service from tray"""
        self.root.after(0, self._stop_service)

    def _quit_app(self, icon=None, item=None):
        """Quit application completely"""
        if self.service:
            self.service.stop()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.quit()
        self.root.destroy()

    def run(self):
        """Run the application"""
        self.root.mainloop()


def main():
    """Main entry point"""
    try:
        app = MainWindow()
        app.run()
    except Exception as e:
        logger.error(f"Application error: {e}")
        messagebox.showerror("Erro", f"Erro na aplicação: {e}")


if __name__ == '__main__':
    main()
