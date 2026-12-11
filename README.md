# Kompas Actu TV : La Matinale sur Kompas

**Un journal vidéo quotidien fabriqué et publié automatiquement sur YouTube, à partir des articles de [kompasactu.com](https://kompasactu.com)**

> **EN summary:** An automated daily video news bulletin. Every morning, a GitHub Actions workflow pulls the latest articles from the Kompas Actu WordPress site, writes a script, generates a free text-to-speech voice-over, renders 1080p slides with Python (Pillow), assembles an MP4 with ffmpeg and uploads it to YouTube through the YouTube Data API. It runs at zero cost and needs no manual work.

---

## Ce que fait le projet

Chaque matin, sans intervention humaine :

```
Articles du jour (API WordPress)  →  Script du journal  →  Voix de synthèse gratuite
   →  Diapositives 1920×1080  →  Montage vidéo MP4  →  Miniature + titre + description  →  Envoi sur YouTube
```

| Étape | Outil |
|---|---|
| Récupération des articles | API REST WordPress, avec l'API publique WordPress.com en secours |
| Voix off | edge-tts (voix « fr-FR-DeniseNeural »), avec gTTS en secours |
| Diapositives | Python + Pillow (bandeau, rubrique, titre, résumé, photo de l'article) |
| Montage | ffmpeg (un segment par article, puis assemblage) |
| Publication | YouTube Data API v3 (OAuth avec jeton de rafraîchissement) |
| Planification | GitHub Actions, tous les jours vers 6 h 15 (heure d'Ottawa) |

## Points de conception

- **Coût nul :** voix gratuites, minutes GitHub Actions et API publiques.
- **Robustesse :** une solution de secours à chaque étape sensible (source des articles, voix) et 3 essais pour la voix principale.
- **Sécurité :** les clés YouTube sont stockées dans les secrets GitHub, jamais dans le code. Sans clés, la vidéo est fabriquée et conservée, mais pas envoyée.
- **Traçabilité :** chaque épisode (vidéo, miniature, métadonnées) est gardé 7 jours dans les artefacts du workflow.
- **Paramétrable :** site, nombre d'articles, voix et nom de la présentatrice se règlent par variables d'environnement.

## Structure

```
.github/workflows/matinale.yml   # planification quotidienne + bouton de lancement manuel
make_episode.py                  # fabrication de l'épisode (articles → voix → diapos → MP4)
upload_youtube.py                # envoi sur YouTube + miniature
requirements.txt                 # dépendances Python
```

## Lancer en local

```bash
pip install -r requirements.txt   # ffmpeg doit aussi être installé
python make_episode.py            # crée out/episode.mp4, out/miniature.jpg, out/meta.json
```

## Projet lié

- [kompas-actu](https://github.com/lebantu7-design/kompas-actu) : le site d'information et son circuit de publication automatisé.

---

**Auteur :** Boris Lontsi Tsakem, logisticien et étudiant en sciences des données appliquées (La Cité, Ottawa)
[LinkedIn](https://www.linkedin.com/in/boris-lontsi-tsakem) · [GitHub](https://github.com/lebantu7-design)
