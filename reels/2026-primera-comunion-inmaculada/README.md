# Reel · Primeras Comuniones · Fiesta de la Inmaculada Concepción 2026

Reel vertical (1080×1920, 30 fps, ~48 s) del Colegio Oratorio Don Bosco, Santiago.

## Estructura (cortes sincronizados con los compases de la música, 72 bpm)

| Tiempo | Escena | Texto |
|---|---|---|
| 0:00 | Gancho: la comunión, plano cerrado que se abre | PRIMERA COMUNIÓN 2026 · *Recibir a Jesús por primera vez* |
| 0:03 | Iglesia llena + corona de 12 estrellas (Ap 12,1) | *Fiesta de la* Inmaculada Concepción |
| 0:07 | Acercamiento a la imagen de la Inmaculada | *Bajo el manto de María* |
| 0:10 | Desenfoque a tarjeta histórica | 8 de diciembre de 1841 · Don Bosco comenzó su Oratorio con un joven y un Avemaría |
| 0:13 | Estudiantes en la iglesia | *185 años después,* su Oratorio sigue celebrando |
| 0:17 | Secuencia rápida (homilía, familias, oración, velas) | sin texto |
| 0:23 | El cirio | «Ustedes son la luz del mundo» Mt 5,14 |
| 0:27 | Bendiciones como fotos apiladas | sin texto |
| 0:30 | Consagración | «Yo soy el pan de vida» Jn 6,35 |
| 0:33 | Clímax: la comunión, destello de luz | *Amén* (caligrafía que se escribe) |
| 0:37 | Dúo: niño y niña con micrófono | «La santidad consiste en estar siempre alegres» Santo Domingo Savio |
| 0:41 | Foto grupal sobre el acorde final | *Primera Comunión* 2026 · Gracias, familias, por caminar con ellos |
| 0:44 | Cierre institucional | Colegio Oratorio Don Bosco · *María Inmaculada, ruega por nosotros* |

Identidad: negro y dorado del escudo, azul marino del uniforme y azul mariano para la Inmaculada.
Tipografías (Google Fonts, licencia OFL): Playfair Display, Great Vibes, Montserrat, Cormorant Garamond.
**El logo oficial no está incluido**: Instagram no fue accesible desde aquí y el escudo de las fotos tiene ~40 px. Con el PNG oficial se reemplaza el nombre en texto del marco y del cierre.

## Cómo regenerarlo

```bash
pip install numpy pillow scipy        # y ffmpeg con libx264
python3 music.py musica.wav timeline.json
python3 render.py --media CARPETA_FOTOS --fonts CARPETA_FUENTES \
  --audio musica.wav --timeline timeline.json \
  --out salida/reel.mp4 --noaudio-out salida/reel_sin_musica.mp4
# vista previa de cuadros sueltos:
python3 render.py ... --preview 1.6,35.2,46.0 --preview-dir salida/
```

## Privacidad

Las fotos, los videos y el Reel final muestran a menores de edad. **No se versionan** (ver `.gitignore`): este repositorio es público.
