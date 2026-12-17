# Guide Sécuritaire : Compiler sur GitHub Actions et Installer via Sideloadly (Windows)

Ce guide permet de compiler votre propre app `BagueBridge.ipa` **100 % gratuitement** dans le cloud GitHub (avec le dernier Xcode sur `macos-latest`) sans Mac récent, puis de la signer **localement** avec votre Apple ID gratuit via Sideloadly sur Windows.

---

## Sécurité : pourquoi cette méthode est sûre
- Aucun certificat tiers douteux : le `.ipa` compilé par GitHub est **non signé** et provient uniquement de **votre** code Swift visible dans `ios-bridge/BagueBridge/`.
- Aucun mot de passe Apple ID n'est envoyé sur GitHub : la signature se fait **en local sur votre PC Windows** via Sideloadly.
- [`.gitignore`](../.gitignore) exclut déjà `ai-agent/.env` (votre clé API Gemini ne sera jamais poussée sur GitHub).
- *(Conseil optionnel)* Pour encore plus d'isolation, vous pouvez créer un **Apple ID secondaire gratuit** dédié uniquement au sideloading de vos tests.

---

## Étape 1 : Créer un dépôt GitHub privé et compiler le `.ipa`

1. Créez un compte gratuit sur https://github.com (si ce n'est pas déjà fait) et créez un nouveau dépôt **Private** nommé par exemple `bague-ia`.
2. Sur votre PC Windows (dans `c:\Users\Business\Desktop\bague-ia`), vérifiez d'abord que `ai-agent/.env` n'est **pas** suivi par Git :
   ```powershell
   cd c:\Users\Business\Desktop\bague-ia
   git init
   git status
   ```
   *(Vérifiez dans `git status` que `ai-agent/.env` n'apparaît PAS dans la liste.)*
3. Poussez votre code sur votre dépôt privé :
   ```powershell
   git add .
   git commit -m "Initial Bague IA (ai-agent, ring-simulator, ios-bridge)"
   git branch -M main
   git remote add origin https://github.com/<VOTRE_PSEUDO>/bague-ia.git
   git push -u origin main
   ```
4. Sur GitHub, ouvrez l'onglet **Actions** de votre dépôt :
   - Le workflow **Build iOS Unsigned IPA** démarre automatiquement (ou cliquez sur **Run workflow**).
   - Patientez ~2 à 4 minutes jusqu'à la coche verte.
   - Cliquez sur l'exécution terminée, puis téléchargez l'artefact **`BagueBridge-unsigned-ipa`** en bas de page et dézippez-le pour obtenir **`BagueBridge-unsigned.ipa`**.

---

## Étape 2 : Installer Sideloadly sur votre MSI Windows

1. Téléchargez **Sideloadly** uniquement depuis le site officiel : https://sideloadly.io/ (version Windows 64-bit).
2. **Pilotes Apple USB sur Windows (requis pour Sideloadly) :**
   - Sideloadly a besoin des versions **web** (hors Microsoft Store) d'**iTunes** et **iCloud** pour Windows (les liens officiels directs sont affichés dans Sideloadly / sur sideloadly.io si absents).
   - *Astuce :* n'installez pas la version Microsoft Store d'iTunes, Sideloadly ne la détecte pas.
3. Redémarrez le PC si demandé après installation des pilotes Apple.

---

## Étape 3 : Signer et installer sur votre iPhone

> ⚠️ **Important concernant le port USB :** Sideloadly exige que l'iPhone soit détecté par câble USB **au moins une fois** (nettoyez délicatement le port avec un cure-dent en bois si de la poussière bloque le contact, ou testez avec un autre câble/iPhone). Une fois le 1er jumelage fait, vous pourrez activer le rafraîchissement en Wi-Fi.

1. Lancez **Sideloadly** sur Windows.
2. Branchez l'iPhone en USB et touchez **Faire confiance à cet ordinateur** sur l'écran de l'iPhone (saisissez votre code PIN).
3. Dans Sideloadly :
   - **iDevice :** vérifiez que votre iPhone apparaît.
   - **IPA :** glissez-déposez `BagueBridge-unsigned.ipa`.
   - **Apple Account :** entrez votre Apple ID gratuit.
   - **Advanced options :** laissez **Signing mode: Normal** et **Anisette: Local** (ou *Use automatic bundle ID* coché). Cochez **Wi-Fi sideloading** si disponible pour les futures mises à jour sans câble.
4. Cliquez sur **Start** (entrez le mot de passe Apple ID + le code 2FA reçu sur l'iPhone).

---

## Étape 4 : Activer l'app sur l'iPhone

1. **Certificat développeur :**
   - Sur l'iPhone : **Réglages > Général > VPN et gestion de l'appareil** > touchez votre Apple ID > **Faire confiance** (`Trust`).
2. **Mode Développeur (iOS 16+) :**
   - **Réglages > Confidentialité et sécurité > Mode développeur** > Activez et redémarrez l'iPhone.
3. **Lancer `BagueBridge` :**
   - Acceptez les 3 demandes : **Bluetooth**, **Reconnaissance vocale**, **Réseau local**.
   - *(Rappel : avec un Apple ID gratuit, la signature expire au bout de **7 jours** ; il suffit de re-cliquer sur Start dans Sideloadly pour prolonger de 7 jours.)*

---

## Étape 5 : Tester la chaîne complète (Windows + iPhone sur le même Wi-Fi)

1. Terminal 1 (PC) — Serveur IA :
   ```powershell
   cd c:\Users\Business\Desktop\bague-ia\ai-agent
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
2. Terminal 2 (PC) — Simulateur BLE :
   ```powershell
   cd c:\Users\Business\Desktop\bague-ia\ring-simulator
   python simulator.py
   ```
3. Sur l'iPhone (`BagueBridge`) :
   - Entrez `http://<IP_LOCALE_PC>:8000` (trouvée via `ipconfig` sur Windows), cliquez sur **Tester**, puis **Scanner / Connecter**.
   - Appuyez sur **`[ESPACE]`** dans le Terminal 2 du PC : l'audio 7s passe par BLE, Apple Speech le transcrit gratuitement, et Gemini exécute la commande dans `ai-agent/notes.md` !
