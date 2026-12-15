#!/usr/bin/env bash
# Gera o projeto Gradle do jogo pra abrir no Android Studio.
# Rode no Linux ou no WSL2 (Windows). Demora na primeira vez (baixa SDK, NDK e compila o Python + pygame).
set -e
cd "$(dirname "$0")"

echo "== 1/4 dependencias do sistema"
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip python3-venv autoconf automake libtool \
    pkg-config zlib1g-dev libncurses-dev libffi-dev libssl-dev cmake build-essential

echo "== 2/4 buildozer + python-for-android"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install buildozer cython

echo "== 3/4 compilando (gera tambem um APK de teste em bin/)"
buildozer -v android debug

echo "== 4/4 copiando o projeto Gradle"
DIST=$(find .buildozer/android/platform -type f -name build.gradle -path "*dists/bandeira3d/*" -maxdepth 6 \
       | head -n1 | xargs -r dirname)
if [ -z "$DIST" ]; then
    echo "Nao achei o projeto Gradle em .buildozer/android/platform/*/dists/. Veja o log acima."; exit 1
fi
rm -rf android_studio_project
cp -r "$DIST" android_studio_project
echo
echo "Pronto: $(pwd)/android_studio_project"
echo "No Android Studio: File > Open > escolha essa pasta."
