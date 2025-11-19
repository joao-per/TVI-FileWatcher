# File Watcher Uploader TVI 📁➡️☁️

Aplicação Windows desenvolvida para a TVI que monitoriza automaticamente uma pasta, agrupa ficheiros em lotes comprimidos (ZIP) com checksums SHA256, e envia para servidor FTP.

## ✨ Funcionalidades

- 🔍 **Monitorização automática** de pasta em tempo real
- 📦 **Agrupamento em lotes configurável** - Define quantos ficheiros por batch (1-10)
- 🔐 **Checksums SHA256** - Verifica integridade de cada ficheiro
- 📤 **Upload FTP** com SSL/TLS, chunks, e retry automático
- 🧪 **MODO DE TESTE** - Guarda no Desktop em vez de enviar para FTP (para verificação)
- ⚙️ **Configurações avançadas** na UI:
  - Ficheiros mínimos por batch
  - Intervalo de verificação (1-60 segundos)
  - Tentativas máximas (1-20)
  - Intervalo entre tentativas (5-300 segundos)
- 🚀 **Inicio automático** com Windows
- 🎨 **UI moderna** em português de Portugal com logo TVI
- 📊 **Logging** completo de todas as operações
- ♻️ **Retry automático** configurável em caso de falha

## 🎯 Como Usar

### Opção 1: Executar o .EXE (Recomendado)

1. **Compilar o executável:**
   ```bash
   build.bat
   ```
   Isto cria `dist\FileWatcherUploader_TVI.exe` - **um único ficheiro standalone com logo TVI**

2. **Executar:**
   - Duplo-clique em `FileWatcherUploader_TVI.exe`
   - Não precisa de instalar Python ou dependências!

### Opção 2: Executar com Python

1. **Instalar Python 3.8+** (se ainda não tiver)

2. **Instalar dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Executar directamente:**
   ```bash
   python watch_uploader.py
   ```

## ⚙️ Configuração

### Interface Gráfica

Ao abrir a aplicação, verás várias secções organizadas:

#### 📁 Pasta Monitorizada
- **Pasta a vigiar** - Pasta que será monitorizada (default: `C:\Watched`)
- Botão "Procurar..." para seleccionar pasta

#### 🧪 Modo de Teste
- **☑️ Activar Modo de Teste** - **IMPORTANTE!** Activa isto primeiro para testar
  - Quando activo: guarda ZIPs no Desktop em pasta configurável
  - Quando desactivo: envia para FTP real
- **Pasta de saída** - Onde guardar os ZIPs em modo teste (default: `Desktop\FTP_Test_Output`)

#### 🌐 Configurações FTP
- **Servidor** - Host FTP (ex: `ftp.tvi.pt`)
- **Porta** - Porta FTP (normalmente `21`)
- **Utilizador** - Nome de utilizador FTP
- **Password** - Password FTP (mostrada como •••)
- **Caminho remoto** - Pasta no servidor (ex: `/uploads`)
- **☑️ Usar SSL/TLS** - Activar encriptação

#### ⚙️ Configurações Avançadas
- **Ficheiros mínimos por batch** - Quantos ficheiros esperar antes de criar ZIP (1-10)
  - Ex: 2 = aguarda 2 ficheiros antes de enviar
  - Ex: 5 = aguarda 5 ficheiros antes de enviar
- **Intervalo de verificação** - De quanto em quanto tempo verificar pasta (1-60 seg)
- **Tentativas máximas** - Quantas vezes tentar enviar em caso de falha (1-20)
- **Intervalo entre tentativas** - Tempo entre tentativas falhadas (5-300 seg)

#### Opções Gerais
- **☑️ Iniciar automaticamente com o Windows** - Auto-start ao ligar PC

### 🧪 Como Testar (RECOMENDADO ANTES DE USAR FTP)

1. **Activa "Modo de Teste"** ✅
2. Define a pasta de saída (ou usa default no Desktop)
3. Define **"Ficheiros mínimos por batch"** (ex: 2)
4. Clica **"💾 Guardar Configuração"**
5. Clica **"▶ Iniciar Serviço"**
6. Copia 2+ ficheiros para a pasta monitorizada (ex: `C:\Watched`)
7. Aguarda 5-10 segundos
8. **Verifica a pasta de teste** - deves ter um ZIP com `batch_YYYYMMDD_HHMMSS.zip`
9. Abre o ZIP e verifica:
   - Os teus ficheiros estão lá
   - Existe um `checksums.txt` com os SHA256 hashes

Se tudo estiver OK, **desactiva o Modo de Teste** e configura o FTP real.

## 📂 Estrutura de Ficheiros

```
FileWatcherUploaderPython/
├── watch_uploader.py       # Código principal (~650 linhas)
├── logo.png                # Logo TVI (ícone da aplicação)
├── requirements.txt        # Dependências: PyInstaller e Pillow
├── build.bat              # Script de compilação em português
├── README.md              # Este ficheiro
└── dist/                  # Pasta criada após build
    └── FileWatcherUploader_TVI.exe  # ⭐ Executável final com logo
```

### Ficheiros de Configuração (criados automaticamente)

```
%APPDATA%\FileWatcherUploader\
├── config.json            # Todas as configurações (FTP, pastas, opções avançadas)
├── app.log               # Log de operações
```

## 🔧 Como Funciona

1. **Monitorização:**
   - Verifica a pasta no intervalo configurado (default: 5 segundos)
   - Detecta ficheiros novos e estáveis (não em escrita)

2. **Processamento:**
   - Quando há ≥ X ficheiros (configurável), cria um lote
   - Calcula SHA256 de cada ficheiro
   - Comprime tudo num ZIP: `batch_YYYYMMDD_HHMMSS.zip`
   - Adiciona `checksums.txt` ao ZIP com os hashes

3. **Envio:**
   - **Modo Teste:** Copia ZIP para pasta configurada no Desktop
   - **Modo Normal:** Envia por FTP com chunks (8KB)
   - Retry automático com configurações ajustáveis
   - Status actualizado em tempo real na UI

4. **Limpeza:**
   - Apaga ficheiros originais após sucesso
   - Mantém logs para auditoria

## 📋 Requisitos de Sistema

- **OS:** Windows 7/8/10/11
- **Python:** 3.8+ (apenas se executar `.py` directamente)
- **Dependências:**
  - PyInstaller 6.0+ (para compilar)
  - Pillow 10.0+ (para carregar logo TVI)
- **Espaço:** ~30MB para o executável
- **Rede:** Acesso FTP ao servidor (se não estiver em modo teste)

## 🐛 Resolução de Problemas

### O serviço não inicia
- Verifica se a pasta monitorizada existe
- Vê os logs em `%APPDATA%\FileWatcherUploader\app.log`

### Ficheiros não são enviados
- **Verifica o Modo de Teste** - Se estiver activo, vai para Desktop, não FTP
- Verifica **"Ficheiros mínimos por batch"** - pode estar à espera de mais ficheiros
- Confirma credenciais FTP
- Verifica conectividade de rede
- Olha os logs para erros específicos

### Erro "Python not found" ao compilar
- Instala Python 3.8+ de [python.org](https://python.org)
- Marca "Add Python to PATH" durante instalação

### ZIP não contém ficheiros esperados
- Aguarda que ficheiros sejam estáveis (cópia completa)
- Ajusta "Ficheiros mínimos por batch" conforme necessário
- Verifica logs para ver quando batch é criado

### Logo TVI não aparece
- Certifica-te que `logo.png` está na mesma pasta que `watch_uploader.py`
- Reinstala Pillow: `pip install --upgrade Pillow`

## 🔐 Segurança

- Passwords guardadas em **texto simples** em `config.json`
- Ficheiro está em `%APPDATA%` (acessível apenas ao user actual)
- **Recomendação:** Usa credenciais FTP dedicadas com permissões limitadas
- SSL/TLS disponível para encriptar transferências FTP

## 📝 Logs

Logs guardados em: `%APPDATA%\FileWatcherUploader\app.log`

Contém:
- Ficheiros detectados
- Batches criados (quando e com quantos ficheiros)
- Uploads (sucesso/falha)
- Tentativas de retry
- Erros e excepções

## 🎨 Personalização

Edita `watch_uploader.py` para alterar defaults ou comportamento:

```python
# Linha 40-54: Configurações padrão
DEFAULT_CONFIG = {
    'min_files_per_batch': 2,        # Ficheiros mínimos por batch
    'check_interval': 5,             # Intervalo de verificação (segundos)
    'max_retries': 5,                # Tentativas máximas
    'retry_delay': 30,               # Delay entre tentativas (segundos)
    # ... outras opções
}
```

## 📦 Compilação Avançada

O `build.bat` já está optimizado, mas podes personalizar:

```bash
# Com ícone personalizado
pyinstaller --onefile --windowed --name "MeuApp" --icon=meuicone.ico --add-data "logo.png;." watch_uploader.py

# Debug mode (com consola)
pyinstaller --onefile --name "MeuApp" --icon=logo.png --add-data "logo.png;." watch_uploader.py
```

## 🆘 Suporte

Problemas? Verifica:

1. **Logs:** `%APPDATA%\FileWatcherUploader\app.log`
2. **Config:** `%APPDATA%\FileWatcherUploader\config.json`
3. **Testa em Modo de Teste primeiro!**
4. **Verifica configuração "Ficheiros mínimos por batch"**

## 🎬 Desenvolvido para TVI

Interface em português de Portugal com logo oficial TVI.

Todas as configurações são ajustáveis através da interface gráfica moderna e intuitiva.

---

**Desenvolvido em Python 🐍 | Simples, Robusto, Configurável ✅**

**© 2024 TVI - Television Independent**
