; Fabrique Loupiot-Installation.exe à partir du dossier vierge. D'abord : python Installateur/fabriquer.py
#define Nom "Loupiot"
#ifndef Version
  #define Version "1"
#endif
[Setup]
AppId={{7B0C5B7E-6C0B-4D57-9B0B-3F1E6B1D2A90}
AppName={#Nom}
AppVersion={#Version}
AppMutex=JARVIS-partage
DefaultDirName={localappdata}\Programs\{#Nom}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=Vierge\LICENCE.txt
InfoBeforeFile=Vierge\LISEZ-MOI.txt
OutputDir=Sortie
OutputBaseFilename={#Nom}-Installation
Compression=lzma2/normal
LZMANumBlockThreads=4
LZMAUseSeparateProcess=yes
WizardStyle=modern
UninstallDisplayName={#Nom}
UninstallDisplayIcon={app}\logo.ico
SetupIconFile=Vierge\logo.ico
WizardSmallImageFile=Page\images\logo.png

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Mettre un raccourci sur le Bureau"
Name: "demarrage"; Description: "Démarrer avec Windows"; Flags: unchecked

[Files]
Source: "Vierge\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#Nom}"; Filename: "{app}\Python\pythonw.exe"; Parameters: "-s -E ""{app}\lanceur.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\logo.ico"; AppUserModelID: "Loupiot"
Name: "{autodesktop}\{#Nom}"; Filename: "{app}\Python\pythonw.exe"; Parameters: "-s -E ""{app}\lanceur.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\logo.ico"; AppUserModelID: "Loupiot"; Tasks: bureau
Name: "{userstartup}\{#Nom}"; Filename: "{app}\Python\pythonw.exe"; Parameters: "-s -E ""{app}\lanceur.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\logo.ico"; AppUserModelID: "Loupiot"; Tasks: demarrage

[UninstallDelete]
; La mémoire (Workspace\organisation.sqlite3) reste sauf si l'utilisateur accepte de l'effacer : voir [Code].
Type: filesandordirs; Name: "{app}\Python"
Type: filesandordirs; Name: "{app}\Workspace\Studio"
Type: filesandordirs; Name: "{app}\MiseAJour"
Type: filesandordirs; Name: "{app}\Moteur"
Type: filesandordirs; Name: "{app}\Moteur.neuf"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\Workspace\__pycache__"
Type: filesandordirs; Name: "{app}\Workspace\GamingGuard\__pycache__"
Type: files; Name: "{userstartup}\{#Nom}.lnk"
Type: files; Name: "{app}\vision_live.txt"
Type: files; Name: "{app}\jarvis_voix.*"
Type: files; Name: "{app}\telephone_voix.*"
Type: files; Name: "{app}\journal.log"
Type: files; Name: "{app}\amis_discord.txt"

[UninstallRun]
; Avant d'effacer les fichiers : aucun accès (mails, agenda, télé, LED) ne reste dans le coffre de Windows.
Filename: "{app}\Python\python.exe"; Parameters: "-s -E ""{app}\coffre.py"" vider"; Flags: runhidden; RunOnceId: "coffre"

[Code]
procedure CurUninstallStepChanged(Etape: TUninstallStep);
var
  Effacer: Boolean;
begin
  if Etape = usPostUninstall then
  begin
    if UninstallSilent then
      Effacer := ExpandConstant('{param:MEMOIRE|}') = 'effacer'
    else
      Effacer := MsgBox('Effacer aussi sa mémoire : souvenirs, rendez-vous, conversations et sauvegardes ?' + #13#10 + 'Réponds Non si tu comptes le réinstaller.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
    if Effacer then
    begin
      // Seulement ses fichiers à lui : le dossier choisi peut contenir autre chose. RemoveDir n'efface qu'un dossier vide.
      DelTree(ExpandConstant('{app}\Workspace\organisation.sqlite3*'), False, True, False);
      RemoveDir(ExpandConstant('{app}\Workspace'));
      DelTree(ExpandConstant('{app}\Donnees\courriers\*.jpg'), False, True, False);
      RemoveDir(ExpandConstant('{app}\Donnees\courriers'));
      RemoveDir(ExpandConstant('{app}\Donnees'));
      RemoveDir(ExpandConstant('{app}'));
      DelTree(ExpandConstant('{%USERPROFILE}\{#Nom}-Sauvegardes\jarvis-*.zip'), False, True, False);
      RemoveDir(ExpandConstant('{%USERPROFILE}\{#Nom}-Sauvegardes'));
    end;
  end;
end;

[Run]
Filename: "{app}\Python\pythonw.exe"; Parameters: "-s -E ""{app}\lanceur.pyw"""; WorkingDir: "{app}"; Description: "Démarrer {#Nom}"; Flags: nowait postinstall skipifsilent
