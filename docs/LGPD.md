# LGPD: como funciona a anonimização

## Regra
Ao marcar uma solicitação como **Atendida**, no mesmo instante e sem volta:
* **Nome** → "Paciente anonimizado".
* **Contato** → apagado.
* **CPF** (campo opcional do Novo registro) → apagado.
* **Descrição** → modo **limpar** (padrão) remove CPF, CNPJ, telefones, e-mails, números longos (RG, SUS, prontuário),
  datas de nascimento e nomes; modo **apagar** troca o texto todo por "[Descrição removida na anonimização]".
Escolha o modo em **Configurações > Segurança > Privacidade**.

## Contatos ativos (sem anonimização)
A página **Contatos ativos** guarda nome, CPF, telefone e histórico de ligações/WhatsApp de pacientes em acompanhamento. Por decisão da
instituição, **esses dados NÃO são anonimizados** e permanecem até alguém excluir o paciente (**Excluir** apaga também o histórico).
Cuidados: o CPF aparece mascarado nas telas (use *Mostrar CPF* só quando precisar); proteja o computador (BitLocker, PIN do programa);
os backups também guardam o caderno; apague os pacientes cujo acompanhamento terminou, conforme a regra de retenção do hospital.

## Imagens anexadas

Prints e fotos podem mostrar dados do paciente. Por isso, com a anonimização ligada, **marcar a solicitação como "Atendida"
apaga também as imagens dela** (banco, arquivo compactado e backups da pasta de backups). Apagar a solicitação ou o paciente
apaga as imagens. As imagens dos pacientes do caderno de contatos não são anonimizadas (mesma regra do caderno) e saem ao excluir o paciente.
As imagens são reduzidas e regravadas sem metadados (EXIF/GPS). Evite anexar documentos completos: prefira capturar só a área necessária.
Cada imagem fica em torno de 100 a 500 KB; como o banco e os backups diários (14 cópias, limitados a 500 MB no total) guardam as imagens, o tamanho da pasta de dados cresce com o uso. Limites: 10 imagens por item; a captura usa o monitor principal; arquivos de imagem podem ser arrastados do Explorador do Windows para a janela (ou use Adicionar / Ctrl+V).

## Campos opcionais e avisos ao digitar
Nenhum campo do formulário é obrigatório (só é preciso preencher ao menos um para salvar). O contato ganha máscara de telefone
ao sair do campo, e o programa **avisa**, sem bloquear, quando o contato parece um CPF ou quando a descrição parece ter CPF,
telefone, e-mail, número de documento, data de nascimento ou nome de pessoa. É só um alerta: a limpeza definitiva acontece ao atender.

## Chave geral: ligar e desligar
* **Padrão: LIGADA.** Em **Configurações > Segurança > Privacidade** há o interruptor *Anonimização ligada*.
* **Desligar** pede confirmação: ao atender, nome, contato e descrição **ficam guardados** no computador. Use só com
  autorização do responsável pela LGPD. O que já foi anonimizado não volta, e registros atendidos com a chave desligada
  podem ser editados.
* **Ligar de novo** anonimiza na hora todo atendido que ficou sem anonimizar (e limpa os backups).
* **Trava pela TI:** em `configuracao.json`, `"anonimizacao": true` (ou `false`) fixa a chave para todos os usuários do computador e a tela
  não consegue alterar. Sem essa chave, cada usuário decide. Recomendado para a equipe: `"anonimizacao": true`.
* Cada troca fica registrada em `erros.log`.

## Garantias técnicas
(valem com a chave ligada)
* A mudança de status e a anonimização acontecem **na mesma transação**; gatilhos do banco servem de reforço.
* Não há "Desfazer" nem edição de registro atendido; reabrir exige confirmação e **não recupera** os dados.
* O banco usa `secure_delete` e é compactado (VACUUM) após anonimizar, para não restar o texto antigo no arquivo.
* Backups da pasta de backups são higienizados; os criptografados (.dbx) após o desbloqueio com o PIN.
* Ao abrir o programa (e ao restaurar backup), todo registro "Atendida" ainda não anonimizado é anonimizado.
* Sem Supabase: nenhum dado sai do computador. Bancos antigos são migrados sozinhos (colunas/tabelas de sincronização removidas).

## Limites (leia)
* A limpeza do texto livre é **automática por padrões** e não garante 100% (ex.: nome todo em maiúsculas que não esteja no
  campo Nome). Para garantia total use o modo **apagar**; sugerimos validar a escolha com o encarregado (DPO).
* Cópias fora da pasta de backups (pen drive, e-mail), arquivos `corrompido-*` e exportações CSV já feitas **não** são alteradas.
* Registros **pendentes** guardam dados pessoais normalmente: proteja o computador (BitLocker, PIN, bloqueio por inatividade).
* O programa não substitui o prontuário.

## Se você usava o Supabase
1. Os dados já enviados **continuam no seu projeto Supabase**. Apague a tabela (ou o projeto) em supabase.com.
2. Gere novas chaves/exclua o projeto: a URL e a chave pública antigas permanecem no histórico do GitHub.
3. Verifique contas de usuários criadas no Supabase e remova-as.
