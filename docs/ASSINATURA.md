# Assinatura digital do .exe

Assinar o `Anotacoes.exe` e o instalador (Authenticode) reduz alertas do SmartScreen e bloqueios de antivírus e permite à TI
liberar o programa por **editor** (certificado), sem depender do hash de cada versão.

## O que é preciso
Um **certificado de assinatura de código** (comprado de uma autoridade como DigiCert, Sectigo, SSL.com etc.; a instituição pode já ter
um). Um certificado criado por você mesmo ("autoassinado") só é aceito nos computadores onde a TI o instalar como confiável (GPO),
e **não** remove o alerta do SmartScreen em outros.

O programa funciona sem assinatura; o recurso só liga quando o certificado existe.

## Na Release automática (GitHub Actions)
1. Converta o `.pfx` para Base64 (PowerShell): `[Convert]::ToBase64String([IO.File]::ReadAllBytes("certificado.pfx")) | Set-Clipboard`
2. **Settings > Secrets and variables > Actions > New repository secret**:
   * `CERT_PFX_BASE64`: cole o Base64;
   * `CERT_PFX_SENHA`: senha do .pfx.
3. Na próxima Release, o `Anotacoes.exe` e o `Anotacoes-Instalador.exe` saem assinados (o passo falha a Release se a assinatura não conferir).
   O `SHA256.txt` é calculado depois da assinatura.

## No seu computador
Instale o Windows SDK (signtool) e defina `ASSINAR_PFX` (caminho do .pfx) e `ASSINAR_SENHA` antes de rodar `scripts\build.bat`.
Ou: `powershell -File scripts\assinar.ps1 -Arquivos dist\Anotacoes.exe`.

## Cuidados
* Nunca coloque o `.pfx` nem a senha no repositório (o `.gitignore` já ignora `*.pfx`).
* Certificados de assinatura de código vencem (1 a 3 anos): renove e troque o segredo.
* Chaves em token/HSM (exigência de algumas autoridades) não funcionam no Actions: nesse caso assine no computador com o token.
