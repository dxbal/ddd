# Levar o Bandeira 3D pro Android Studio

O jogo e Python + pygame, entao o Android Studio nao abre os .py direto: ele abre um projeto
Gradle que embute o Python e o pygame. Quem gera esse projeto e o python-for-android (via buildozer).

## Passo a passo
1. Precisa de Linux ou WSL2 no Windows (PowerShell: `wsl --install`), com ~10 GB livres e internet.
2. Dentro dessa pasta: `./gerar_android_studio.sh`
   (instala dependencias, baixa SDK/NDK 28c, compila e deixa um APK de teste em `bin/`)
3. Saiu a pasta `android_studio_project/`. No Android Studio: File > Open > essa pasta.
   - Windows + WSL: abra pelo caminho `\\wsl$\<sua-distro>\...\android_studio_project`.
   - Se pedir, aceite instalar o SDK/NDK e deixe o Studio criar o `local.properties`.
4. Run no celular (depuracao USB) ou emulador (use x86_64 so se trocar `android.archs` no spec).

## Modo offline
Depois do passo 2, ainda com internet, rode `./importar_offline.sh`: ele baixa as dependencias no cache do Gradle e grava `org.gradle.offline=true` no projeto. So depois disso o Studio abre sem rede.

## Mudou o Python?
O Android Studio nao reempacota os .py. Rode `./gerar_android_studio.sh` de novo
(rapido depois da 1a vez) ou so `buildozer android debug`.

## Importante
- Nao consegui rodar o build aqui (sem acesso ao SDK/NDK), entao este caminho NAO foi testado de ponta a ponta.
- O p4a so tem receita do `pygame` classico (2.x SDL2), nao do `pygame-ce` que usei nos testes no PC.
  Pelo que usei da API deve funcionar, mas se der erro em tempo de execucao, o `adb logcat -s python` mostra qual.
- A receita do pygame no p4a e marcada como "usavel, mas incompleta".
