{
  age,
  buildGoModule,
  lib,
  makeWrapper,
}:
buildGoModule {
  name = "sept-install-secrets";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.fileFilter (file: file.hasExt "go" || file.name == "go.mod") ./.;
  };
  vendorHash = null;
  nativeBuildInputs = [ makeWrapper ];
  # The tests encrypt with it
  nativeCheckInputs = [ age ];
  postInstall = ''
    wrapProgram $out/bin/sept-install-secrets --prefix PATH : ${lib.makeBinPath [ age ]}
  '';
  meta.mainProgram = "sept-install-secrets";
}
