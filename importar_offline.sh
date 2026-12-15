#!/usr/bin/env bash
# Prepara o projeto Gradle pra abrir no Android Studio em MODO OFFLINE.
# Rode depois do ./gerar_android_studio.sh e ainda COM internet:
# o modo offline so funciona com as dependencias ja baixadas no cache do Gradle.
set -e
cd "$(dirname "$0")"
P=android_studio_project
[ -d "$P" ] || { echo "Falta $P/. Rode ./gerar_android_studio.sh primeiro."; exit 1; }

SDK="${ANDROID_SDK_ROOT:-$HOME/.buildozer/android/platform/android-sdk}"
echo "sdk.dir=$SDK" > "$P/local.properties"

cd "$P"
chmod +x gradlew
echo "== baixando dependencias no cache do Gradle (precisa de internet nesta etapa)"
./gradlew --no-daemon assembleDebug

echo "== ativando modo offline"
touch gradle.properties
grep -q '^org.gradle.offline' gradle.properties \
  && sed -i 's/^org.gradle.offline.*/org.gradle.offline=true/' gradle.properties \
  || echo 'org.gradle.offline=true' >> gradle.properties

echo
echo "Pronto. No Android Studio: File > Open > $(pwd)"
echo "Confira: Settings > Build, Execution, Deployment > Gradle Build > marque 'Offline work' (se nao estiver)."
