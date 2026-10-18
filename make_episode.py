"""Fabrique un episode de « La Matinale sur Kompas » a partir des derniers
articles publies sur kompasactu.com.

Etapes : articles (API WordPress) -> texte -> voix gratuite (edge-tts)
-> diapositives (Pillow) -> video MP4 (ffmpeg).
Tout est produit dans le dossier out/.
"""
import asyncio
import datetime as dt
import html
import io
import json
import os
import re
import subprocess
import textwrap
from pathlib import Path

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

SITE = os.environ.get("KATV_SITE", "https://kompasactu.com")
NB_ARTICLES = int(os.environ.get("KATV_NB_ARTICLES", "6"))
VOIX = os.environ.get("KATV_VOIX", "fr-FR-DeniseNeural")
PRESENTATRICE = os.environ.get("KATV_PRESENTATRICE", "Ngo Esther")

OUT = Path("out")
ASSETS = Path("assets")
W, H = 1920, 1080
BLEU = (11, 25, 48)
ROUGE = (200, 30, 45)
BLANC = (255, 255, 255)
GRIS = (190, 200, 215)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def police(taille, gras=True):
    noms = ["DejaVuSans-Bold.ttf" if gras else "DejaVuSans.ttf"]
    dossiers = ["/usr/share/fonts/truetype/dejavu", str(ASSETS)]
    for d in dossiers:
        for n in noms:
            p = Path(d) / n
            if p.exists():
                return ImageFont.truetype(str(p), taille)
    return ImageFont.load_default()


def nettoyer(texte):
    texte = re.sub(r"<[^>]+>", " ", texte or "")
    texte = html.unescape(texte)
    texte = re.sub(r"\[&hellip;\]|\[…\]|\[\.\.\.\]", "", texte)
    return re.sub(r"\s+", " ", texte).strip()


def resume(texte, max_car=320):
    phrases = re.split(r"(?<=[.!?])\s+", texte)
    out = ""
    for p in phrases:
        if len(out) + len(p) > max_car and out:
            break
        out = (out + " " + p).strip()
    return out[:max_car]


WPCOM_SITE_ID = os.environ.get("KATV_WPCOM_ID", "256529645")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36 KompasActuTV"}


def articles_wpcom():
    """Secours : API publique WordPress.com (Jetpack), non bloquee par l'hebergeur."""
    url = f"https://public-api.wordpress.com/rest/v1.1/sites/{WPCOM_SITE_ID}/posts/"
    params = {"number": NB_ARTICLES, "fields": "title,excerpt,URL,featured_image,categories"}
    r = requests.get(url, params=params, timeout=30, headers=UA)
    r.raise_for_status()
    res = []
    for p in r.json().get("posts", []):
        cats = list((p.get("categories") or {}).keys())
        res.append({
            "titre": nettoyer(p.get("title", "")),
            "resume": resume(nettoyer(p.get("excerpt", ""))),
            "rubrique": nettoyer(cats[0]) if cats else "",
            "image": p.get("featured_image") or None,
            "lien": p.get("URL", SITE),
        })
    return res


def articles():
    url = f"{SITE}/wp-json/wp/v2/posts"
    params = {"per_page": NB_ARTICLES, "_embed": "wp:featuredmedia,wp:term"}
    try:
        r = requests.get(url, params=params, timeout=30, headers=UA)
        r.raise_for_status()
    except Exception as e:
        print("Site direct indisponible, passage par WordPress.com :", str(e)[:120])
        return articles_wpcom()
    res = []
    for p in r.json():
        emb = p.get("_embedded", {})
        img = None
        try:
            img = emb["wp:featuredmedia"][0]["source_url"]
        except (KeyError, IndexError, TypeError):
            pass
        rubrique = ""
        try:
            rubrique = emb["wp:term"][0][0]["name"]
        except (KeyError, IndexError, TypeError):
            pass
        res.append({
            "titre": nettoyer(p["title"]["rendered"]),
            "resume": resume(nettoyer(p["excerpt"]["rendered"])),
            "rubrique": nettoyer(rubrique),
            "image": img,
            "lien": p.get("link", SITE),
        })
    return res


def date_fr(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def charger_image(url):
    if not url:
        return None
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception as e:  # image facultative
        print("Image ignoree:", url, e)
        return None


def ecrire(draw, xy, texte, fnt, couleur, largeur_car, interligne=1.25, max_lignes=None):
    x, y = xy
    lignes = textwrap.wrap(texte, largeur_car)
    if max_lignes and len(lignes) > max_lignes:
        lignes = lignes[:max_lignes]
        lignes[-1] = lignes[-1].rstrip(" ,.;:") + "…"
    for l in lignes:
        draw.text((x, y), l, font=fnt, fill=couleur)
        y += int(fnt.size * interligne)
    return y


def bandeau(draw, jour):
    draw.rectangle([0, 0, W, 110], fill=ROUGE)
    draw.text((60, 28), "LA MATINALE SUR KOMPAS", font=police(52), fill=BLANC)
    t = jour.upper()
    f = police(34, gras=False)
    draw.text((W - 60 - draw.textlength(t, font=f), 40), t, font=f, fill=BLANC)
    draw.rectangle([0, H - 80, W, H], fill=(5, 14, 30))
    draw.text((60, H - 60), "kompasactu.com  •  Kompas Actu TV", font=police(32, False), fill=GRIS)


def portrait():
    for nom in ("presentatrice.png", "presentatrice.jpg", "presentatrice.jpeg"):
        p = ASSETS / nom
        if p.exists():
            return Image.open(p).convert("RGB")
    return None


def diapo_intro(jour, chemin):
    img = Image.new("RGB", (W, H), BLEU)
    d = ImageDraw.Draw(img)
    bandeau(d, jour)
    p = portrait()
    if p:
        p = ImageOps.fit(p, (620, 760))
        img.paste(p, (W - 60 - 620, 170))
        d.text((W - 60 - 620, 945), PRESENTATRICE, font=police(40), fill=BLANC)
    d.text((80, 300), "Bonjour !", font=police(110), fill=BLANC)
    ecrire(d, (80, 470), "L'essentiel de l'actualité du jour, en quelques minutes.",
           police(54, False), GRIS, 34)
    img.save(chemin)


def diapo_article(a, i, n, jour, chemin):
    img = Image.new("RGB", (W, H), BLEU)
    d = ImageDraw.Draw(img)
    photo = charger_image(a["image"])
    x_txt, larg = 80, 44
    if photo:
        photo = ImageOps.fit(photo, (820, 870))
        img.paste(photo, (W - 820, 110))
        larg = 30
    bandeau(d, jour)
    y = 170
    tag = (a["rubrique"] or "Actualité").upper()
    ft = police(34)
    d.rectangle([x_txt, y, x_txt + d.textlength(tag, font=ft) + 40, y + 60], fill=ROUGE)
    d.text((x_txt + 20, y + 10), tag, font=ft, fill=BLANC)
    d.text((x_txt + d.textlength(tag, font=ft) + 70, y + 10), f"{i}/{n}", font=ft, fill=GRIS)
    y = ecrire(d, (x_txt, y + 110), a["titre"], police(64), BLANC, larg - 6, max_lignes=4)
    ecrire(d, (x_txt, y + 30), a["resume"], police(38, False), GRIS, larg + 4, max_lignes=7)
    img.save(chemin)


def diapo_fin(jour, chemin):
    img = Image.new("RGB", (W, H), BLEU)
    d = ImageDraw.Draw(img)
    bandeau(d, jour)
    d.text((80, 320), "Merci de nous suivre !", font=police(96), fill=BLANC)
    ecrire(d, (80, 480), "Tous les détails sur kompasactu.com. Abonnez-vous et activez la cloche.",
           police(54, False), GRIS, 40)
    img.save(chemin)


async def voix_edge(texte, chemin):
    await edge_tts.Communicate(texte, VOIX, rate="+0%").save(str(chemin))


def voix(texte, chemin):
    """Voix gratuite : Microsoft Edge en priorite, Google (gTTS) en secours."""
    for essai in range(3):
        try:
            asyncio.run(voix_edge(texte, chemin))
            return
        except Exception as e:
            print(f"Voix Edge indisponible (essai {essai + 1}) :", str(e)[:120])
    from gtts import gTTS
    gTTS(texte, lang="fr", tld="fr").save(str(chemin))
    print("Voix de secours gTTS utilisee")


def segment_video(image, audio, sortie):
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "25",
        "-i", str(image), "-i", str(audio),
        "-af", "apad=pad_dur=0.8",
        "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-r", "25",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-shortest", str(sortie)], check=True)


def main():
    OUT.mkdir(exist_ok=True)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-4))).date()
    jour = date_fr(today)
    liste = articles()
    if not liste:
        raise SystemExit("Aucun article trouve sur le site.")

    segments = [("intro", f"Bonjour et bienvenue dans La Matinale sur Kompas. Nous sommes le {jour}. "
                          f"Je suis {PRESENTATRICE}, et voici l'essentiel de l'actualité.")]
    for i, a in enumerate(liste, 1):
        rub = f"{a['rubrique']}. " if a["rubrique"] else ""
        segments.append((f"a{i:02d}", f"{rub}{a['titre']}. {a['resume']}"))
    segments.append(("fin", "C'est la fin de cette Matinale. Retrouvez tous les détails sur "
                            "kompas actu point com. Abonnez-vous à la chaîne, et à demain !"))

    morceaux = []
    for cle, texte in segments:
        png, mp3, mp4 = OUT / f"{cle}.png", OUT / f"{cle}.mp3", OUT / f"{cle}.mp4"
        if cle == "intro":
            diapo_intro(jour, png)
        elif cle == "fin":
            diapo_fin(jour, png)
        else:
            i = int(cle[1:])
            diapo_article(liste[i - 1], i, len(liste), jour, png)
        voix(texte, mp3)
        segment_video(png, mp3, mp4)
        morceaux.append(mp4)
        print("OK", cle)

    (OUT / "liste.txt").write_text("".join(f"file '{m.name}'\n" for m in morceaux))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(OUT / "liste.txt"), "-c", "copy", str(OUT / "episode.mp4")],
                   check=True)
    Image.open(OUT / "intro.png").convert("RGB").resize((1280, 720)).save(OUT / "miniature.jpg", quality=90)

    titres = "\n".join(f"• {a['titre']} — {a['lien']}" for a in liste)
    meta = {
        "title": f"La Matinale sur Kompas — {jour}"[:100],
        "description": (f"L'essentiel de l'actualité du {jour}, présenté par {PRESENTATRICE}.\n\n"
                        f"Au sommaire :\n{titres}\n\nTous les articles : {SITE}\n"
                        "#KompasActu #Actualité #Afrique"),
        "tags": ["Kompas Actu", "actualité", "Afrique", "Cameroun", "La Matinale"],
    }
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print("Episode pret :", OUT / "episode.mp4")


if __name__ == "__main__":
    main()
