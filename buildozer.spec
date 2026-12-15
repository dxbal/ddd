[app]
title = Bandeira 3D
package.name = bandeira3d
package.domain = org.bandeira
source.dir = .
source.include_exts = py
source.exclude_dirs = android_studio_project, .buildozer, bin, .venv, p4a-recipes, android, .github
version = 1.0
# p4a so tem receita do pygame classico (SDL2), nao do pygame-ce
requirements = python3==3.11.13,hostpython3==3.11.13,pygame,websocket-client,certifi
orientation = landscape
fullscreen = 1
android.permissions = INTERNET
android.api = 36
android.minapi = 24
android.ndk = 28c
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
p4a.bootstrap = sdl2

# Google Play: AAB no release (o workflow troca pra apk na segunda passada)
android.release_artifact = aab
# aumente a cada envio novo pra Play Store (1, 2, 3...)
android.numeric_version = 1
android.extra_manifest_application_arguments = ./android/manifest_app.xml
icon.filename = %(source.dir)s/android/icon.png
presplash.filename = %(source.dir)s/android/presplash.png
android.presplash_color = #1A1A2E
# versoes travadas pra o build nao mudar sozinho
p4a.branch = master
p4a.commit = 58d21141f17c889bf8585f5665921d72028f8831
p4a.local_recipes = ./p4a-recipes

[buildozer]
log_level = 2
warn_on_root = 1
