#!/usr/bin/env python3
"""Soumet en review App Store Connect le dernier build d'une version, captures comprises.

Usage (depuis la racine du dépôt de l'app) :
    python3 publish_ios.py <version> [notes de version] [--essai]

Variables d'environnement :
    BUNDLE_ID                                   identifiant de l'app (org.breizhzion.xxx)
    ASC_KEY_ID, ASC_ISSUER_ID, ASC_PRIVATE_KEY  clé App Store Connect API (contenu du .p8)

Appelé par .github/workflows/mobile-publish-ios.yml. Une seule copie pour tout le parc : un
correctif se fait ici, jamais dans un dépôt d'app.

--essai : lit tout et dit ce qui serait fait, sans rien écrire chez Apple.

Idempotent : une version, un build, des notes ou des captures déjà en place ne sont pas refaits,
et une soumission déjà en cours n'est pas recréée.

Captures : seulement si le dépôt de l'app a store-listing/captures.json, par exemple
    {"ios": {"APP_IPHONE_67": {"fr-FR": "store-listing/ios"},
             "APP_IPAD_PRO_3GEN_129": {"fr-FR": "store-listing/ios/ipad"}}}
Chaque dossier donne les PNG `NN-nom.png` dans l'ordre de la fiche. Apple recopie dans une
nouvelle version les captures de la précédente : sans ce fichier, la fiche les garde telles
quelles. Un type d'écran ou une langue absents du fichier ne sont jamais touchés.
"""
import base64
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request

BASE = "https://api.appstoreconnect.apple.com/v1"
CONFIG_CAPTURES = os.path.join("store-listing", "captures.json")
# États d'une version dont la fiche se modifie encore.
MODIFIABLES = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED",
               "INVALID_BINARY"}
# États d'une version qui a été en vente : l'app a alors un historique, et des « Nouveautés ».
PUBLIEES = {"READY_FOR_SALE", "REPLACED_WITH_NEW_VERSION", "REMOVED_FROM_SALE",
            "DEVELOPER_REMOVED_FROM_SALE"}

ESSAI = False


def jwt_token():
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    header = {"alg": "ES256", "kid": os.environ["ASC_KEY_ID"], "typ": "JWT"}
    now = int(time.time())
    payload = {"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 1200,
               "aud": "appstoreconnect-v1"}

    def b64url(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    signing_input = b64url(json.dumps(header, separators=(",", ":")).encode()) + b"." + \
        b64url(json.dumps(payload, separators=(",", ":")).encode())
    private_key = serialization.load_pem_private_key(os.environ["ASC_PRIVATE_KEY"].encode(), password=None)
    r, s = decode_dss_signature(private_key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    return (signing_input + b"." + b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def api(method, path, token, body=None):
    if ESSAI and method != "GET":
        raise RuntimeError(f"ecriture {method} {path} tentee en mode essai")
    url = path if path.startswith("http") else BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} -> {e.code}: {e.read().decode()}")


def ecrire(texte, method, path, token, body=None):
    """Une écriture chez Apple : faite, ou seulement annoncée en mode essai."""
    if ESSAI:
        print(f"[essai] {texte}")
        return None
    return api(method, path, token, body)


def garde_notes(notes):
    """Le garde des notes du kit mobile, copié dans chaque app (scripts/garde_notes.py)."""
    sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))
    try:
        import garde_notes as g
    except ImportError:
        raise SystemExit("scripts/garde_notes.py absent du depot de l'app (kit mobile)")
    g.verifier(notes)


# ---------------------------------------------------------------- captures

def lire_png(chemin):
    with open(chemin, "rb") as f:
        contenu = f.read()
    if contenu[:8] != b"\x89PNG\r\n\x1a\n" or contenu[12:16] != b"IHDR":
        raise SystemExit(f"{chemin} : pas un PNG")
    largeur, hauteur = struct.unpack(">II", contenu[16:24])
    if contenu[25] in (4, 6):
        raise SystemExit(f"{chemin} : canal alpha, refuse par App Store Connect (convertir en RGB)")
    return contenu, (largeur, hauteur)


def captures_du_dossier(dossier):
    """Les PNG `NN-nom.png` du dossier, dans l'ordre de la fiche : (nom, contenu, md5, taille)."""
    if not os.path.isdir(dossier):
        raise SystemExit(f"Captures : dossier {dossier} introuvable")
    noms = sorted(n for n in os.listdir(dossier)
                  if n.endswith(".png") and n[:2].isdigit() and n[2] == "-")
    if not noms:
        raise SystemExit(f"Captures : aucun PNG NN-nom.png dans {dossier}")
    out = []
    for n in noms:
        contenu, taille = lire_png(os.path.join(dossier, n))
        out.append((n, contenu, hashlib.md5(contenu).hexdigest(), taille))
    return out


def envoyer_capture(token, set_id, nom, contenu, md5):
    """Les trois étapes d'Apple : réserver, téléverser par morceaux, confirmer par l'empreinte."""
    r = api("POST", "/appScreenshots", token, {"data": {
        "type": "appScreenshots",
        "attributes": {"fileName": nom, "fileSize": len(contenu)},
        "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": set_id}}},
    }})
    shot_id = r["data"]["id"]
    for op in r["data"]["attributes"]["uploadOperations"]:
        morceau = contenu[op["offset"]:op["offset"] + op["length"]]
        req = urllib.request.Request(op["url"], data=morceau, method=op["method"])
        for h in op.get("requestHeaders", []):
            req.add_header(h["name"], h["value"])
        urllib.request.urlopen(req).read()
    fin = api("PATCH", f"/appScreenshots/{shot_id}", token, {"data": {
        "type": "appScreenshots", "id": shot_id,
        "attributes": {"uploaded": True, "sourceFileChecksum": md5},
    }})
    etat = fin["data"]["attributes"].get("assetDeliveryState") or {}
    if etat.get("errors"):
        raise SystemExit(f"Capture {nom} refusee : {etat['errors']}")


def synchroniser_captures(token, version_id, state):
    if not os.path.exists(CONFIG_CAPTURES):
        print(f"Captures : pas de {CONFIG_CAPTURES}, la fiche garde ses captures.")
        return
    with open(CONFIG_CAPTURES, encoding="utf-8") as f:
        config = json.load(f).get("ios", {})
    # Les fichiers sont lus et contrôlés même quand rien ne sera envoyé : une erreur de
    # configuration se voit dès l'essai, pas le jour de la soumission.
    # Un dossier à null VIDE l'emplacement : Apple recopie tous les emplacements d'une version à
    # l'autre, donc une app qui change de taille d'iPhone garderait sinon l'ancien en ligne.
    voulu = {(t, loc): (captures_du_dossier(d) if d is not None else [])
             for t, par_loc in config.items() for loc, d in par_loc.items()}
    for (t, loc), fichiers in sorted(voulu.items()):
        tailles = sorted({f[3] for f in fichiers})
        print(f"Captures {t} {loc} : " + (f"{len(fichiers)} dans le depot, tailles {tailles}" if fichiers
                                           else "emplacement a vider"))
    if state not in MODIFIABLES:
        print(f"Captures : version en etat {state}, fiche non modifiable, rien envoye.")
        return
    locs = {l["attributes"]["locale"]: l["id"] for l in
            api("GET", f"/appStoreVersions/{version_id}/appStoreVersionLocalizations", token)["data"]}
    for (type_ecran, locale), fichiers in sorted(voulu.items()):
        if locale not in locs:
            raise SystemExit(f"Captures : la version n'a pas de langue {locale} (langues : {sorted(locs)})")
        jeux = api("GET", f"/appStoreVersionLocalizations/{locs[locale]}/appScreenshotSets", token)
        set_id = {s["attributes"]["screenshotDisplayType"]: s["id"] for s in jeux["data"]}.get(type_ecran)
        en_ligne = api("GET", f"/appScreenshotSets/{set_id}/appScreenshots", token)["data"] if set_id else []
        attendu = [m for _, _, m, _ in fichiers]
        if [s["attributes"].get("sourceFileChecksum") for s in en_ligne] == attendu:
            print(f"Captures {type_ecran} {locale} : deja a jour.")
            continue
        if ESSAI:
            print(f"[essai] Captures {type_ecran} {locale} : {len(en_ligne)} en ligne remplacees par {len(fichiers)}.")
            continue
        if not fichiers:
            api("DELETE", f"/appScreenshotSets/{set_id}", token)
            restants = {s["attributes"]["screenshotDisplayType"] for s in api(
                "GET", f"/appStoreVersionLocalizations/{locs[locale]}/appScreenshotSets", token)["data"]}
            if type_ecran in restants:
                raise SystemExit(f"Captures {type_ecran} {locale} : emplacement toujours present apres suppression")
            print(f"Captures {type_ecran} {locale} : emplacement vide ({len(en_ligne)} retirees), relu.")
            continue
        if set_id is None:
            set_id = api("POST", "/appScreenshotSets", token, {"data": {
                "type": "appScreenshotSets",
                "attributes": {"screenshotDisplayType": type_ecran},
                "relationships": {"appStoreVersionLocalization": {
                    "data": {"type": "appStoreVersionLocalizations", "id": locs[locale]}}},
            }})["data"]["id"]
        for s in en_ligne:
            api("DELETE", f"/appScreenshots/{s['id']}", token)
        for nom, contenu, md5, _ in fichiers:
            envoyer_capture(token, set_id, nom, contenu, md5)
        # Apple traite les fichiers après la confirmation : une relecture immédiate peut voir
        # un état intermédiaire (Carriole 1.19.2, 2026-12-18 : échec à la relecture, fiche
        # conforme quelques minutes plus tard). On relit jusqu'à 2 minutes avant de conclure.
        for essai_relecture in range(24):
            relu_md5 = [s["attributes"].get("sourceFileChecksum") for s in
                        api("GET", f"/appScreenshotSets/{set_id}/appScreenshots", token)["data"]]
            if relu_md5 == attendu:
                break
            time.sleep(5)
        else:
            raise SystemExit(f"Captures {type_ecran} {locale} : la fiche relue ne correspond pas au depot "
                             f"(relu {relu_md5}, attendu {attendu})")
        print(f"Captures {type_ecran} {locale} : {len(fichiers)} envoyees et relues.")


# ---------------------------------------------------------------- publication

def main():
    global ESSAI
    args = [a for a in sys.argv[1:] if a != "--essai"]
    ESSAI = "--essai" in sys.argv[1:]
    if len(args) not in (1, 2):
        raise SystemExit("Usage: publish_ios.py <version> [notes de version] [--essai]")
    version = args[0]
    whats_new = args[1] if len(args) == 2 and args[1].strip() else "Corrections et ameliorations."
    bundle_id = os.environ.get("BUNDLE_ID", "").strip()
    manquants = [v for v in ("BUNDLE_ID", "ASC_KEY_ID", "ASC_ISSUER_ID", "ASC_PRIVATE_KEY")
                 if not os.environ.get(v, "").strip()]
    if manquants:
        raise SystemExit(f"Variables manquantes : {', '.join(manquants)} (secrets du depot ou de l'environnement)")
    garde_notes(whats_new)
    token = jwt_token()
    if ESSAI:
        print("MODE ESSAI : aucune ecriture chez Apple.")

    apps = api("GET", f"/apps?filter[bundleId]={bundle_id}", token)
    if not apps["data"]:
        raise SystemExit(f"Aucune app App Store Connect pour {bundle_id}")
    app_id = apps["data"][0]["id"]

    builds = api("GET", f"/builds?filter[app]={app_id}&filter[preReleaseVersion.version]={version}"
                        f"&filter[processingState]=VALID&sort=-uploadedDate&limit=1", token)
    if not builds["data"]:
        raise SystemExit(f"Aucun build VALID trouve pour la version {version}")
    build_id = builds["data"][0]["id"]
    print(f"Build trouve : {build_id}")

    # GET_COLLECTION sur /appStoreVersions avec filtres est refusé à cette clé (403, seul
    # GET_INSTANCE l'est) : passer par la ressource imbriquée sous l'app, filtrer ici.
    versions = api("GET", f"/apps/{app_id}/appStoreVersions?limit=50", token)["data"]
    meme = [v for v in versions if v["attributes"].get("versionString") == version]
    modifiables = [v for v in versions if v["attributes"].get("appStoreState") in MODIFIABLES]
    if meme:
        version_id, state = meme[0]["id"], meme[0]["attributes"]["appStoreState"]
        print(f"Version App Store Connect existante ({version_id}), etat : {state}")
        if state in PUBLIEES:
            print(f"Version {version} deja publiee : rien a faire (une nouvelle version passe par un nouveau tag).")
            return
    elif modifiables:
        # Une version encore modifiable porte un autre numéro (cas de la toute première
        # publication). Apple refuse d'en créer une seconde (409 « You cannot create a new
        # version of the App in the current state ») : on renumérote celle-ci.
        version_id, state = modifiables[0]["id"], modifiables[0]["attributes"]["appStoreState"]
        ancien = modifiables[0]["attributes"].get("versionString")
        ecrire(f"version {ancien} renumerotee en {version}", "PATCH", f"/appStoreVersions/{version_id}", token,
               {"data": {"type": "appStoreVersions", "id": version_id, "attributes": {"versionString": version}}})
        print(f"Version en preparation {ancien} ({version_id}) renumerotee en {version}.")
    else:
        created = ecrire(f"version {version} creee", "POST", "/appStoreVersions", token, {"data": {
            "type": "appStoreVersions",
            "attributes": {"versionString": version, "platform": "IOS"},
            "relationships": {"app": {"data": {"type": "apps", "id": app_id}}},
        }})
        if created is None:
            print("[essai] Fin : la version n'existe pas encore, captures non comparees.")
            synchroniser_captures(token, None, "A_CREER")
            return
        version_id = created["data"]["id"]
        state = created["data"]["attributes"].get("appStoreState") or "PREPARE_FOR_SUBMISSION"
        print(f"Version App Store Connect creee : {version_id}")

    ecrire(f"build {build_id} attache", "PATCH", f"/appStoreVersions/{version_id}/relationships/build", token,
           {"data": {"type": "builds", "id": build_id}})

    # Une première publication n'a pas de « Nouveautés » : Apple refuse le champ tant qu'aucune
    # version n'a jamais été en vente.
    if any(v["attributes"].get("appStoreState") in PUBLIEES for v in versions):
        for loc in api("GET", f"/appStoreVersions/{version_id}/appStoreVersionLocalizations", token)["data"]:
            ecrire(f"notes de version {loc['attributes']['locale']}", "PATCH",
                   f"/appStoreVersionLocalizations/{loc['id']}", token,
                   {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"],
                             "attributes": {"whatsNew": whats_new}}})
        print("Notes de version mises a jour.")
    else:
        print("Premiere publication : pas de notes de version.")

    synchroniser_captures(token, version_id, state)

    en_cours = api("GET", f"/reviewSubmissions?filter[app]={app_id}&filter[platform]=IOS"
                          f"&filter[state]=READY_FOR_REVIEW,WAITING_FOR_REVIEW,IN_REVIEW", token)
    if en_cours["data"]:
        print(f"Une reviewSubmission est deja en cours ({en_cours['data'][0]['id']}), rien a faire.")
        return
    if ESSAI:
        print(f"[essai] Version {version} soumise en review.")
        return
    soumission = api("POST", "/reviewSubmissions", token, {"data": {
        "type": "reviewSubmissions", "attributes": {"platform": "IOS"},
        "relationships": {"app": {"data": {"type": "apps", "id": app_id}}},
    }})["data"]["id"]
    api("POST", "/reviewSubmissionItems", token, {"data": {
        "type": "reviewSubmissionItems",
        "relationships": {
            "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": soumission}},
            "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}},
        },
    }})
    api("PATCH", f"/reviewSubmissions/{soumission}", token, {"data": {
        "type": "reviewSubmissions", "id": soumission, "attributes": {"submitted": True}}})
    print(f"Version {version} soumise en review App Store.")


if __name__ == "__main__":
    main()
