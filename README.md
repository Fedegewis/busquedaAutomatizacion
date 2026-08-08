# Job Application CV Automator

Automatiza la customización del CV para cada oferta laboral usando Claude AI y myats.xyz.

## ¿Qué hace?

1. Scrapea la oferta laboral desde una URL (LinkedIn o página de empresa)
2. Claude adapta tu CV al puesto: reescribe el summary, reordena bullets por relevancia, elige los proyectos más relevantes
3. Inyecta el CV customizado en myats.xyz y descarga el PDF automáticamente

El PDF queda en la carpeta `output/` listo para adjuntar.

## Setup

### 1. Clonar el repo

```bash
git clone <url-del-repo>
cd <carpeta>
```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Configurar API key

Crear un archivo `.env` en la raíz del proyecto (no se sube al repo):

```
ANTHROPIC_API_KEY=sk-ant-api03-...
```

Conseguís la key en [console.anthropic.com](https://console.anthropic.com) → API Keys.

## Uso

```bash
python main.py
```

El script te pide la URL de la oferta, confirmás, y en ~30 segundos tenés el PDF en `output/`.

## Estructura

```
├── main.py               # Punto de entrada
├── job_scraper.py        # Scrapea la oferta desde la URL
├── cv_customizer.py      # Llama a Claude para customizar el CV
├── myats_downloader.py   # Automatiza myats.xyz y descarga el PDF
├── cv_base.json          # Tu CV completo en formato myats (fuente de verdad)
├── output/               # PDFs generados (ignorado por git)
├── requirements.txt
├── .env.example
└── .env                  # Tu API key (ignorado por git, no subir)
```

## Notas

- **cv_base.json** es tu CV base. Si actualizás tu CV, editá este archivo.
- **output/** y **.env** están en `.gitignore` y no se suben al repo.
- Si LinkedIn bloquea el scraping, el script te pide pegar la descripción manualmente.
- El CV se customiza en el idioma de la oferta (español o inglés).
