# PS4 AutoConnect — LG webOS

Projeto experimental para transmitir o PS4 Pro diretamente para uma TV LG webOS, usando o protocolo Remote Play e uma implementação nativa baseada no projeto aberto [Chiaki-LG](https://github.com/TacticalBill/chiaki-lg).

## Objetivo
- Executar o cliente Remote Play nativamente na TV LG.
- Facilitar a descoberta do PS4 na rede local.
- Oferecer reconexão e inicialização do console quando ele estiver em modo de repouso e configurado para isso.
- Usar autenticação/registro legítimos da PlayStation Network sempre que suportados.

## Estado real do projeto
Esta primeira etapa configura a compilação automatizada do cliente Chiaki-LG para gerar um pacote IPK instalável. Ela **não** implementa ainda uma nova tela de descoberta automática nem um fluxo próprio de login PSN.

O Chiaki-LG upstream suporta PS4 no código, mas o próprio projeto informa que seus testes diretos foram feitos principalmente com PS5. O pareamento/registro é feito previamente no Chiaki-NG e as credenciais são importadas para a TV. Portanto, este projeto não promete remover o PIN nem extrair um PIN da sessão Remote Play. Só será adotado um fluxo sem PIN quando a autenticação oficial/compatível do PSN realmente fornecer as credenciais necessárias.

## Gerar o IPK
1. Abra a aba **Actions** deste repositório.
2. Selecione **Build webOS IPK**.
3. Clique em **Run workflow**.
4. Quando terminar, abra a execução e baixe o artefato **PS4-AutoConnect-IPK**.

Também haverá compilação automática quando houver um push na branch `main`.

## Instalação na TV
A TV precisa estar com Developer Mode habilitado e acessível na mesma rede. O IPK pode ser instalado pelo WebOS Dev Manager ou pelo `ares-install` do webOS CLI.

## Requisitos e limites
- TV LG com webOS compatível com o Chiaki-LG (o upstream declara suporte no código para PS4; compatibilidade varia conforme modelo/versão).
- PS4 com Uso remoto habilitado.
- TV e PS4 na mesma rede local para conexão direta.
- Para acordar o PS4, ele precisa estar em modo de repouso e com a opção de ligar pela rede ativada.
- O app não contorna autenticação da Sony, não adivinha PIN e não captura credenciais da conta.

## Créditos e licenças
O cliente de streaming é baseado em [TacticalBill/chiaki-lg](https://github.com/TacticalBill/chiaki-lg), que declara licença AGPL-3.0, e depende de [streetpea/chiaki-ng](https://github.com/streetpea/chiaki-ng). Consulte as licenças upstream antes de redistribuir builds modificadas.

## Próximas etapas
1. Validar o IPK na TV e confirmar o funcionamento com PS4 Pro.
2. Adaptar identidade/interface do aplicativo sem remover avisos e créditos das licenças.
3. Implementar descoberta local do PS4 e preenchimento automático do IP.
4. Investigar integração PSN suportada pelo Chiaki-NG para reduzir passos manuais de pareamento, sem burlar a autenticação.


## Importar o arquivo chiaki-settings.json (PS4)

A compilação também aplica um importador para o formato JSON nativo do Chiaki:

1. Copie **chiaki-settings.json** para a pasta do aplicativo na TV:
   `/media/developer/apps/usr/palm/applications/org.homebrew.chiaki/`
2. Abra o PS4 AutoConnect, informe o IP local do PS4 e selecione **Importar config.**
3. O app importa `rp_regist_key`, `rp_key`, `rp_key_type` e o MAC do console para `config.json`. O arquivo original é renomeado para `.imported` após a importação.
4. O IP já informado é preservado; o JSON não contém o endereço IP do PS4.

**Limitação importante:** este export JSON não inclui o PSN Account-ID. O cliente atual precisa desse identificador para montar a sessão Remote Play. Se ele já estiver salvo no `config.json`, será preservado; caso contrário, o app avisará que as chaves foram importadas, mas ainda falta o PSN Account-ID. Não é necessário registrar novamente nem fornecer um novo PIN para importar as chaves existentes, mas o identificador da conta ainda precisa ser obtido por um fluxo legítimo do PSN/Chiaki.

O arquivo contém credenciais privadas. Não o envie ao GitHub nem compartilhe publicamente.
