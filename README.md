<div align="center">

<img src="logo.png" width="110" alt="Logo XLink">

# XLink

**Transformez n'importe quel dossier en serveur de partage temporaire.**<br>
Sur le même Wi-Fi ou par Internet. Rien à installer chez les visiteurs : un navigateur suffit.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-18120d?labelColor=18120d&color=f4c196)
![Python](https://img.shields.io/badge/Python-3.10%2B-18120d?labelColor=18120d&color=f4c196)

</div>

---

## Sommaire

- [Aperçu](#aperçu)
- [Fonctionnalités](#fonctionnalités)
- [Installation](#installation)
- [Utilisation](#utilisation)
- [Sécurité](#sécurité)
- [Dépannage](#dépannage)
- [Développement](#développement)
- [Licence](#licence)

## Aperçu

| Application PC | Page des visiteurs |
|:---:|:---:|
| ![Interface de XLink](docs/interface.png) | <img src="docs/mobile.png" width="260" alt="Page mobile"> |

<div align="center"><img src="docs/accueil.png" width="380" alt="Écran de bienvenue"></div>

## Fonctionnalités

**Application**
- Interface en **français ou en anglais** ; la page des visiteurs suit la langue de leur navigateur
- Liste des fichiers reçus, **affiche PNG** avec QR code, raccourcis clavier
- Compte à rebours visible par les visiteurs
- Écran de bienvenue, barre latérale, cartes et notifications aux couleurs de la marque
- Actions rapides : ajouter des fichiers, envoyer le presse-papiers, voir la page comme un visiteur
- Dossiers récents et statistiques en direct

**Partage**
- Mode **Wi-Fi local** ou mode **Internet** (tunnel Cloudflare temporaire)
- Adresse et **QR code**, avec connexion automatique en option
- Trois niveaux de droits : lecture seule, lecture et envoi, **boîte de dépôt**

**Côté visiteur**
- Aperçu des photos, vidéos, audios, PDF et textes
- Recherche, tri, vue liste ou grille
- Téléchargement d'un fichier, d'une sélection ou d'un dossier en ZIP
- Envoi avec progression, annulation et reprise après coupure
- Bloc-notes partagé et création de dossiers

**Envois ciblés et échanges**
- Envoi d'un fichier ou d'un dossier à **un appareil précis**, ou à tous, avec statut vu / téléchargé
- Envoi **entre appareils**, en passant par le PC
- **Demande de fichier** adressée à un appareil
- Discussion entre le PC et les appareils ; profils avec pseudo, avatar et photo
- Partage de **fichiers choisis** sans créer de dossier, glisser-déposer sur la fenêtre
- Envoi de **dossiers entiers** et classement des fichiers reçus par expéditeur
- Lien vers un seul fichier, **code invité** temporaire, QR code du Wi-Fi

**Écrans**
- Écran Android affiché et contrôlé sur le PC grâce à [scrcpy](https://github.com/Genymobile/scrcpy)
- Écran du PC visible depuis un téléphone (Wi-Fi local), avec contrôle accordé à un seul appareil

**Contrôle**
- Droits réglables **appareil par appareil**
- Transferts en cours avec vitesse et annulation
- Réduction près de l'horloge avec notifications
- Profils de partage, thème clair ou sombre, vérification des mises à jour
- Analyse des fichiers reçus par Windows Defender
- Validation manuelle de chaque nouvel appareil
- Blocage, **déblocage en un clic** et déconnexion des visiteurs
- Arrêt automatique et **plafond de données** en mode Internet
- Historique exportable en CSV
- Menu clic droit « Partager avec XLink »

## Installation

### Installateur Windows

Lancez **`XLink-Setup.exe`** : il installe XLink pour votre compte (sans droits administrateur),
crée les raccourcis du **Bureau** et du menu Démarrer, puis propose de lancer l'application.

Désinstallation : **Paramètres Windows → Applications → XLink → Désinstaller**.

> Sans certificat, l'installateur n'est pas signé : Windows SmartScreen peut afficher un avertissement.

### Signature (facultative)

Avec un certificat de signature de code au format `.pfx` :

```bat
set SIGN_PFX=C:\chemin\certificat.pfx
set SIGN_PASSWORD=votre_mot_de_passe
build.bat
```

Le SDK Windows (`signtool`) doit être installé. Sur GitHub Actions, ajoutez les secrets
`SIGN_PFX_BASE64` et `SIGN_PASSWORD`. Ne publiez jamais le certificat dans le dépôt.

### Créer l'installateur avec le script

1. Installez [Python 3.10+](https://www.python.org/downloads/) en cochant **Add python.exe to PATH**.
2. Téléchargez le projet (**Code → Download ZIP**) et décompressez-le.
3. Double-cliquez sur `build.bat`.
4. Vous obtenez `dist\XLink.exe` (portable). Avec [Inno Setup](https://jrsoftware.org/isdl.php)
   installé, le script crée aussi `dist\XLink-Setup.exe`.

### Sans compiler

```bash
pip install -r requirements.txt
python xlink.py
```

### Avec GitHub Actions

Chaque envoi sur la branche `main` lance les tests puis génère l'exécutable.
Ouvrez l'onglet **Actions**, choisissez une exécution réussie et téléchargez **XLink-windows**.

## Utilisation

1. Choisissez un dossier dédié au partage.
2. Sélectionnez **Wi-Fi local** ou **Internet**.
3. Choisissez les droits des visiteurs.
4. Cliquez sur **Démarrer le partage**.
5. Faites scanner le QR code, ou copiez l'invitation.
6. Cliquez sur **Arrêter le partage** pour couper l'accès.

> Au premier usage du mode Internet, XLink propose de télécharger
> [`cloudflared`](https://github.com/cloudflare/cloudflared), l'outil officiel de Cloudflare.

## Sécurité

| Protection | Détail |
|---|---|
| Mot de passe | Obligatoire en mode Internet, jamais enregistré sur le disque |
| Essais répétés | Blocage temporaire après 5 erreurs |
| Périmètre | Accès limité au dossier choisi ; disque entier et dossier personnel refusés |
| Fichiers reçus | Noms nettoyés, aucun écrasement |
| Aperçus | Les fichiers HTML et SVG ne sont jamais affichés |
| Code invité | Lecture seule, expire au bout d'une heure |
| Écran du PC | Désactivé à chaque démarrage, Wi-Fi local seulement, mot de passe ou validation obligatoire |
| Contrôle du PC | Un seul appareil, 10 minutes, bandeau visible avec bouton **Arrêter** |

**Limites à connaître**
- En Wi-Fi local, la connexion est en HTTP, **non chiffrée**.
- En mode Internet, le trafic passe par Cloudflare. Les *Quick Tunnels* sont prévus pour les tests, sans garantie de disponibilité.
- Toute personne qui photographie le QR code à connexion automatique peut entrer.
- Le blocage repose sur l'adresse IP ; il se lève avec **Autoriser de nouveau** ou à l'arrêt du partage.
- Le plafond de données compte les fichiers transférés, pas tout le trafic réseau.
- L'analyse Defender est une aide, pas une garantie.
- **Ne donnez jamais le contrôle du PC à un inconnu** : les arnaques à la fausse assistance sont courantes.
- Le contrôle agit sur l'écran principal et ne peut pas répondre aux fenêtres d'autorisation de Windows.
- Un pseudo ne prouve pas l'identité d'une personne.
- Un lien vers un seul fichier s'ouvre sans mot de passe pendant une heure.

## Raccourcis clavier

| Touche | Action |
|---|---|
| `Ctrl` + `O` | Choisir un dossier |
| `Ctrl` + `Entrée` | Démarrer ou arrêter |
| `Ctrl` + `1` à `6` | Changer de page |

## Dépannage

| Problème | Solution |
|---|---|
| Le téléphone n'ouvre pas la page | Autorisez XLink dans le pare-feu et classez le Wi-Fi en réseau **Privé** |
| Toujours impossible | Certains Wi-Fi publics isolent les appareils : utilisez un partage de connexion |
| Mauvaise adresse affichée | Choisissez une autre adresse dans la liste sous le QR code (VPN, VirtualBox) |
| Pas d'icône sur le `.exe` | Copiez ou renommez le fichier pour contourner le cache d'icônes |
| L'antivirus signale le `.exe` | Faux positif possible avec PyInstaller ; vous pouvez lancer `python xlink.py` |

## Développement

```
xlink.py            Application (CustomTkinter)
features.py         Envois ciblés, discussion, outils, zone de notification
screen.py           Capture d'écran et contrôle du PC
tools.py            scrcpy, mises à jour, Defender, QR Wi-Fi
ui.py               Charte, icônes, écran de bienvenue
i18n.py             Traductions français / anglais
server.py           Serveur HTTP, sessions et fichiers
web.py              Pages vues par les visiteurs
installer.iss       Installateur Windows (Inno Setup)
tests/              Tests du serveur, des traductions et de l'application
.github/workflows/  Tests et build Windows automatiques
```

Lancer les tests :

```bash
python -m unittest discover -s tests -v
```

## Licence

Aucune licence n'est définie pour le moment : tous droits réservés par l'auteur.

---

<div align="center">Développé par <b>Adate alias Kash</b></div>
