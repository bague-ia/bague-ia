# Guide d'installation Mac & iPhone — `/ios-bridge` (`BagueBridge`)

Tout le code Swift / SwiftUI est prêt dans `ios-bridge/BagueBridge/`.  
Aucun compte Apple Developer payant (99 $/an) n'est nécessaire : un **Apple ID gratuit** suffit pour installer et tester l'app sur votre iPhone pendant 7 jours (renouvelable gratuitement en relançant depuis Xcode).

---

## 1. Préparer votre iPhone (à faire sur le téléphone)

1. **Mettez à jour iOS** (iOS 16.0 minimum requis).
2. **Ayez un câble USB** (Lightning ou USB-C selon votre iPhone) pour le premier déploiement depuis le Mac.
3. **Mode Développeur (iOS 16+) :**
   - Ce menu apparaît automatiquement dès que vous branchez l'iPhone au Mac avec Xcode ouvert.
   - Allez dans **Réglages > Confidentialité et sécurité > Mode développeur**, activez-le, puis redémarrez l'iPhone.
4. *(Optionnel déjà installé)* Gardez **nRF Connect for Mobile** pour vérifier le signal BLE si besoin.

---

## 2. Sur le Mac : ouvrir et compiler le projet (100 % gratuit)

1. **Installez Xcode** gratuitement depuis le **Mac App Store**.
2. **Transférez le dossier `bague-ia/ios-bridge`** sur votre Mac (clé USB, AirDrop, Git, iCloud Drive…).

### Option A — Méthode rapide avec XcodeGen (recommandée)
Dans le Terminal du Mac :
```bash
brew install xcodegen
cd /chemin/vers/ios-bridge
xcodegen generate
open BagueBridge.xcodeproj
```

### Option B — Sans XcodeGen (directement dans Xcode)
1. Ouvrez **Xcode > Create New Project > iOS > App**.
   - **Product Name :** `BagueBridge`
   - **Interface :** `SwiftUI`
   - **Language :** `Swift`
   - **Minimum Deployments :** `iOS 16.0`
2. Supprimez les fichiers générés par défaut (`ContentView.swift`, `BagueBridgeApp.swift`).
3. Glissez-déposez tous les fichiers de `ios-bridge/BagueBridge/` (`*.swift` et `Info.plist`) dans le projet Xcode (cochez *Copy items if needed*).
4. Dans l'onglet **Build Settings** de la cible `BagueBridge`, vérifiez que **Info.plist File** pointe bien vers `BagueBridge/Info.plist` (et `GENERATE_INFOPLIST_FILE = NO`).
5. Dans **Signing & Capabilities** :
   - Ajoutez la capability **Background Modes** et cochez **Uses Bluetooth LE accessories** (`bluetooth-central`).

---

## 3. Signer et installer sur votre iPhone (Apple ID gratuit)

1. Branchez votre iPhone au Mac en USB et déverrouillez-le (*Faire confiance à cet ordinateur*).
2. Dans Xcode > **Signing & Capabilities** :
   - Cochez **Automatically manage signing**.
   - Dans **Team**, connectez votre **Apple ID gratuit** (*Personal Team*).
   - Remplacez le **Bundle Identifier** (`com.bagueia.bridge`) par un identifiant unique, ex. `com.votreprenom.baguebridge`.
3. En haut de Xcode, sélectionnez votre **iPhone physique** comme destination (pas le simulateur iOS, car le simulateur Mac ne gère pas le BLE).
4. Cliquez sur **Play (`Cmd + R`)**.
5. Si Xcode indique que le certificat n'est pas approuvé sur l'iPhone :
   - Sur l'iPhone, allez dans **Réglages > Général > VPN et gestion de l'appareil**, sélectionnez votre Apple ID, et touchez **Faire confiance**.
   - Relancez **Play (`Cmd + R`)** dans Xcode.
6. Au premier lancement sur l'iPhone, acceptez les **3 autorisations** :
   - **Bluetooth**
   - **Reconnaissance vocale (Apple Speech)**
   - **Réseau local**

---

## 4. Tester toute la chaîne bout en bout (Windows PC + iPhone)

Assurez-vous que votre **PC Windows et votre iPhone sont sur le même Wi-Fi**.

1. **Sur le PC Windows (Terminal 1 — Serveur IA `/ai-agent`) :**
   Notez l'IP locale du PC avec `ipconfig` (ex: `192.168.1.50`), puis lancez FastAPI accessible sur le réseau local :
   ```powershell
   cd c:\Users\Business\Desktop\bague-ia\ai-agent
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   *(Si le pare-feu Windows bloque les connexions entrantes sur le port 8000, autorisez Python sur le réseau privé.)*

2. **Sur le PC Windows (Terminal 2 — Simulateur BLE `/ring-simulator`) :**
   ```powershell
   cd c:\Users\Business\Desktop\bague-ia\ring-simulator
   python simulator.py
   ```

3. **Sur l'iPhone (`BagueBridge`) :**
   - Saisissez `http://192.168.1.50:8000` (avec l'IP de votre PC) et touchez **Tester** pour vérifier la liaison HTTP avec Gemini.
   - Touchez **Scanner / Connecter** : l'état passe à **Connectée**.
   - Appuyez sur **`[ESPACE]`** dans le Terminal 2 du PC (ou sur **Déclencher test 7s** dans l'app iPhone).
   - L'app reçoit les 1 245 paquets BLE, vérifie le CRC32, transcrit la phrase gratuitement avec Apple Speech, l'envoie à `/ai-agent`, et affiche la réponse Gemini + les outils exécutés (`notes.md` mis à jour sur le PC) !
