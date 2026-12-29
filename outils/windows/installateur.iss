; L'installateur Windows de TagWright. Lancé par outils/compiler.py, qui donne :
;   Version, VersionNombre, Source (le programme), Travail (icône et images).
#define Nom "TagWright"

[Setup]
AppId={{6E0B2C1D-5A37-4B0E-9C1F-7D2A84E3F905}
AppName={#Nom}
AppVersion={#Version}
AppVerName={#Nom} {#Version}
AppPublisher=TagWright
AppPublisherURL=https://github.com/mamasene/TagWright
AppSupportURL=https://github.com/mamasene/TagWright/issues
AppUpdatesURL=https://github.com/mamasene/TagWright/releases
VersionInfoVersion={#VersionNombre}
VersionInfoDescription=Installation de TagWright
; Pour soi seul, sans mot de passe d'administrateur ; ou pour tous, au choix.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#Nom}
DefaultGroupName={#Nom}
DisableProgramGroupPage=yes
DisableDirPage=auto
; Pas de page de licence : Apache 2.0 ne demande pas d'accord. Elle est installée
; avec le programme.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#Travail}\tagwright.ico
WizardImageFile={#Travail}\installation-grande.bmp
WizardSmallImageFile={#Travail}\installation-petite.bmp
UninstallDisplayIcon={app}\TagWright.exe
UninstallDisplayName={#Nom}
OutputBaseFilename=TagWright-{#Version}-installation
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes
#ifdef Signer
SignTool=signature
SignedUninstaller=yes
#endif

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.Bureau=Créer un raccourci sur le Bureau
en.Bureau=Create a desktop shortcut
fr.OuvrirAvec=Proposer TagWright dans « Ouvrir avec » pour les PDF
en.OuvrirAvec=Offer TagWright under "Open with" for PDF files
fr.Lancer=Ouvrir TagWright
en.Lancer=Open TagWright
fr.LisezMoi=Lire le mode d'emploi rapide
en.LisezMoi=Read the quick guide (in French)

[Tasks]
Name: "ouvriravec"; Description: "{cm:OuvrirAvec}"
Name: "bureau"; Description: "{cm:Bureau}"; Flags: unchecked

[InstallDelete]
; Une mise à jour ne garde pas les fichiers d'une ancienne version.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Nom}"; Filename: "{app}\TagWright.exe"
Name: "{autodesktop}\{#Nom}"; Filename: "{app}\TagWright.exe"; Tasks: bureau

[Registry]
; TagWright s'ajoute à la liste, sans devenir le lecteur de PDF habituel.
Root: HKA; Subkey: "Software\Classes\TagWright.pdf"; ValueType: string; ValueData: "PDF"; Flags: uninsdeletekey; Tasks: ouvriravec
Root: HKA; Subkey: "Software\Classes\TagWright.pdf\shell\open\command"; ValueType: string; ValueData: """{app}\TagWright.exe"" ""%1"""; Tasks: ouvriravec
Root: HKA; Subkey: "Software\Classes\Applications\TagWright.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "TagWright"; Flags: uninsdeletekey; Tasks: ouvriravec
Root: HKA; Subkey: "Software\Classes\Applications\TagWright.exe\shell\open\command"; ValueType: string; ValueData: """{app}\TagWright.exe"" ""%1"""; Tasks: ouvriravec
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "TagWright.pdf"; ValueData: ""; Flags: uninsdeletevalue; Tasks: ouvriravec

[Run]
Filename: "{app}\TagWright.exe"; Description: "{cm:Lancer}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\LISEZMOI.txt"; Description: "{cm:LisezMoi}"; Flags: postinstall shellexec skipifsilent unchecked

[UninstallRun]
; Ne pas laisser derrière soi la clé Gemini de l'utilisateur.
Filename: "{sys}\cmdkey.exe"; Parameters: "/delete:TagWright/Gemini"; Flags: runhidden; RunOnceId: "CleGemini"
