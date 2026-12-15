# Gerar o APK e o AAB (pelo GitHub, sem instalar nada)

1. Crie um repositório **privado** em https://github.com/new
2. Envie tudo o que está nesta pasta (`Add file` > `Upload files`), incluindo a pasta `.github`.
   O arquivo `.github/workflows/android.yml` precisa aparecer no repositório.
   Se não aparecer: `Add file` > `Create new file`, digite esse caminho e cole o conteúdo.
3. Em `Settings` > `Secrets and variables` > `Actions` > `New repository secret`, crie:
   - `KEYSTORE_BASE64`: o conteúdo de `KEYSTORE_BASE64.txt` (vem no zip da chave)
   - `KEYSTORE_PASSWORD`: a senha que está em `SENHA.txt`
4. Aba `Actions` > `Gerar APK e AAB` > `Run workflow`. A primeira vez deve demorar bastante (30 a 60 min ou mais).
5. Ao terminar, baixe `Bandeira3D-apk-aab` no fim da página da execução.
   O `.apk` instala direto no celular; o `.aab` é o que vai para a Play Store.

Se der erro, copie o final do log do passo vermelho e me envie.

## Antes de publicar
- A chave de assinatura é a identidade do app. **Guarde o zip da chave** e não o envie ao repositório.
- O nome do pacote é `org.bandeira.bandeira3d` e não muda depois de publicado
  (para trocar, edite `package.domain` / `package.name` no `buildozer.spec` antes).
- A cada atualização na Play, aumente `android.numeric_version` no `buildozer.spec`.

## O que mudou em relação ao projeto original
- `buildozer.spec`: API 36, AAB, 32 e 64 bits, ícone e tela de abertura, versões travadas.
- `main.py`: certificados (certifi) para o modo online funcionar no Android.
- `p4a-recipes/pygame`: pygame 2.6.1 no lugar do 2.1.0.
- `android/`: ícone, tela de abertura e ajuste do botão Voltar.
