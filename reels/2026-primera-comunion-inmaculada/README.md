# Reel · Primeras Comuniones · Fiesta de la Inmaculada Concepción 2026

Reel vertical (1080×1920, 30 fps, ~48,5 s, **sin audio**: la música se agrega en Instagram) del Colegio Oratorio Don Bosco, Santiago.

## Estructura (cortes cada 3,33 s, pulso de 72 bpm: conviene un audio lento)

| Tiempo | Escena | Texto |
|---|---|---|
| 0:00 | Gancho: la comunión, plano cerrado que se abre | ◦ PRIMERA COMUNIÓN 2026 ◦ (hostias) · *Recibir a Jesús por primera vez* |
| 0:03 | Iglesia llena + corona de 12 estrellas (Ap 12,1) | *Fiesta de la* Inmaculada Concepción |
| 0:07 | Acercamiento a la imagen de la Inmaculada | *Bajo el manto de María* |
| 0:10 | Desenfoque a tarjeta histórica + marca de agua del monograma | 8 de diciembre de 1841 · Don Bosco comenzó su Oratorio con un joven y un Avemaría |
| 0:13 | Estudiantes en la iglesia | *185 años después,* María nos sigue llevando a Jesús |
| 0:17 | Secuencia rápida (homilía, familias, oración, velas) | sin texto |
| 0:23 | El cirio | «Ustedes son la luz del mundo» Mt 5,14 |
| 0:27 | Bendiciones como fotos apiladas | sin texto |
| 0:30 | Consagración + cáliz con la hostia | «Yo soy el pan de vida» Jn 6,35 |
| 0:33 | Clímax: la comunión, rayos de luz desde el copón | *Amén* (caligrafía que se escribe) |
| 0:37 | Dúo: niño y niña con micrófono | «Mis amigos serán Jesús y María» Domingo Savio, propósito de su Primera Comunión |
| 0:41 | Foto grupal (cáliz sobre el título) | *Primera Comunión* 2026 · Gracias, familias, por caminar con ellos |
| 0:44 | Cierre: logo oficial coronado por las 12 estrellas, con brillo | Colegio Oratorio Don Bosco · *María Inmaculada, ruega por nosotros* · Primeras Comuniones 2026 |

Identidad: azul (#001139), amarillo (#FCE400) y rojo del logo oficial; azul mariano para la Inmaculada.
Logo: sello circular (como el avatar del colegio) en la esquina superior derecha, a la altura que
sobrevive al recorte 4:5 del feed y lejos de los botones de Instagram; monograma tenue como marca de
agua en los fondos lisos; logo completo en el cierre. El script separa el logo de su fondo azul.
Tipografías (Google Fonts, licencia OFL): Playfair Display, Great Vibes, Montserrat, Cormorant Garamond.

## Cómo regenerarlo

```bash
pip install numpy pillow scipy        # y ffmpeg con libx264
python3 music.py musica.wav timeline.json   # genera los tiempos de corte (y una música opcional)
python3 render.py --media CARPETA_FOTOS --fonts CARPETA_FUENTES --logo logo_oratorio.png \
  --timeline timeline.json --out salida/reel_sin_musica.mp4
# con música incluida: agregar --audio musica.wav
# vista previa de cuadros sueltos:
python3 render.py ... --preview 1.6,35.2,46.0 --preview-dir salida/
```

## Privacidad

Las fotos, los videos y el Reel final muestran a menores de edad. **No se versionan** (ver `.gitignore`): este repositorio es público.
