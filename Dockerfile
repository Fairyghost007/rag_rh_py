# Image de production de Rhéa (Python). Le corpus et les secrets ne sont pas dans l'image :
# le compose les monte en lecture seule au démarrage.
FROM python:3.12-slim
WORKDIR /app

# OCR local (Tesseract), sans service de vision payant
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
ENV PYTHONUNBUFFERED=1

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p donnees journal secrets && chmod 700 secrets

EXPOSE 3000
CMD ["python", "-m", "src.outils.lancer_serveur"]
