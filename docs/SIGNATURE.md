# Signer TagWright

La signature prouve deux choses : qui publie le programme, et que personne ne l'a
modifié depuis. Sans elle, Windows affiche « Éditeur inconnu ».

**Signer ne supprime pas l'avertissement tout de suite.** Windows (SmartScreen)
fait confiance à un éditeur après un certain nombre de téléchargements sans
incident. Depuis 2024, aucun certificat n'évite cette période, même les plus
chers. Seul le Microsoft Store l'évite.

Informations relevées en décembre 2026, à vérifier avant de payer.

## Quel certificat choisir

| Solution | Prix | Nom affiché | Pour qui |
| --- | --- | --- | --- |
| Certum, Open Source Code Signing in the Cloud | environ 49 € | « Open Source Developer », puis votre nom | Une personne seule, tout de suite. **Conseillé pour commencer** |
| SignPath Foundation | gratuit | SignPath Foundation | Un projet libre déjà publié et déjà un peu connu |
| Azure Artifact Signing | environ 10 $ par mois | votre organisation | Les organisations de l'Union européenne ; pas les particuliers européens |
| Certificat OV classique | 150 à 300 $ par an | votre nom ou votre société | Une société |

Un certificat fait soi-même ne sert qu'aux essais : les autres ordinateurs le
refusent.

## Avec Certum, pas à pas

1. Commandez « Open Source Code Signing in the Cloud » sur
   <https://shop.certum.eu>. Votre nom sera public dans la signature.
2. Envoyez les pièces d'identité demandées, et l'adresse du projet :
   <https://github.com/mamasene/TagWright>.
3. Installez SimplySign Desktop sur l'ordinateur et SimplySign sur le téléphone.
   Une fois connecté, le certificat apparaît dans Windows comme une carte.
4. Installez l'outil de signature de Microsoft :

        winget install Microsoft.WindowsSDK.10.0.26100

   `signtool.exe` se trouve alors sous
   `C:\Program Files (x86)\Windows Kits\10\bin`, dans le dossier `x64`.
5. Ouvrez SimplySign Desktop, connectez-vous, puis compilez en donnant la
   commande de signature. `{}` sera remplacé par chaque fichier :

        $env:TAGWRIGHT_SIGNER = 'signtool sign /n "Open Source Developer" /fd sha256 /tr http://time.certum.pl /td sha256 {}'
        python outils/compiler.py

   Le programme, la commande, l'installateur et le désinstallateur sont signés.
   `/tr` ajoute la date : la signature reste valable quand le certificat expire.
6. Vérifiez :

        Get-AuthenticodeSignature dist\TagWright-0.5.0b2-installation.exe

   La réponse doit être `Valid`.

Ne mettez jamais un certificat, un mot de passe ou un code dans le dépôt.

## Avec SignPath Foundation, plus tard

La signature est gratuite, mais le projet doit déjà être publié, avoir une
certaine réputation, exiger la double authentification et être compilé
automatiquement par GitHub. Une page « Politique de signature » est obligatoire.
Conditions : <https://signpath.org/terms>.

## Sans signature, en attendant

Publiez l'empreinte SHA-256 à côté du fichier (`dist/SHA256SUMS.txt`). Chacun
peut la comparer :

    Get-FileHash TagWright-0.5.0b2-installation.exe
