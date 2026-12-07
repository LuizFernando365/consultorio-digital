# 0011 — Preparação da sessão com IA local (Ollama)

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
A terapeuta quer chegar a cada sessão preparada. Ela precisa de um resumo das últimas sessões, dos
pontos que o paciente trouxe e vale retomar e de sugestões de foco. Isso precisa ser feito por um modelo
de linguagem, mas o projeto tem uma regra: **nenhum dado de paciente vai para IA na nuvem**.

## Decisões
- **IA local com o Ollama**, um programa que roda modelos de linguagem no próprio computador e atende em
  `http://127.0.0.1:11434`.
  - O cliente (`app/preparo.py`) **recusa qualquer endereço que não seja deste computador**, mesmo que
    alguém mude a configuração.
  - Modelo padrão: `gemma3:4b`, com cerca de 3,3 GB e bom em português. Ele cabe nos 12 GB do notebook
    junto com o Whisper. Pode ser trocado em `CONSULTORIO_MODELO_PREPARO`.
- **Quando é gerada:**
  - Depois de cada sessão salva, o sistema pede uma nova preparação para o paciente.
  - Ela roda em segundo plano, uma de cada vez, porque a IA usa muita memória. A tela não trava.
  - Também há os botões "Preparar agora" e "Gerar de novo".
- **O que vai no pedido para a IA:**
  - o primeiro nome, a idade e a data de início do paciente;
  - o **resumo anterior**, para que o resumo se acumule de sessão em sessão;
  - as **5 últimas sessões**, cada uma cortada em 2.500 caracteres.
  - As instruções proíbem inventar fatos, fazer diagnóstico ou indicar remédio, e pedem a data de onde
    veio cada fala citada.
- **A resposta** vem em JSON com resumo, pontos para retomar e sugestões. O Ollama segue o esquema
  pedido (`format`), então a resposta chega sempre no mesmo formato.
- **Onde aparece:**
  - na tela "Nova sessão", acima da observação, com a data da última sessão lida e o aviso de que é
    um apoio gerado pela IA;
  - na ficha do paciente, junto de cada sessão, a preparação usada nela fica guardada, recolhida.
- **Guardada no banco criptografado** na tabela `preparosessao`.
  - Ao salvar a sessão, a preparação que estava na tela fica ligada a ela (`usada_na_sessao_id`), e uma
    nova é gerada para a próxima.
  - Preparações nunca são editadas.
  - Uma preparação já usada não é ligada a outra sessão.
- **Sem o Ollama**, a tela mostra "Preparação com IA não instalada" e todo o resto funciona normalmente,
  como o ditado sem o modelo.

## Consequências
- A geração leva de 30 segundos a 2 minutos no notebook, sem placa de vídeo. Como começa logo depois de
  salvar uma sessão, a preparação costuma estar pronta quando a próxima sessão é aberta.
- Teste real com gemma3:4b em 07/12/2026, com dados inventados: cada geração levou de 40 a 85 s.
  - A IA citou uma data que não existia, então o pedido ficou mais rígido:
    - só vale citar as datas das sessões listadas;
    - o pedido avisa que a próxima sessão ainda não aconteceu;
    - a temperatura caiu para 0,1.
  - Um pedaço solto no fim do resumo é limpo pelo código.
- Modelos pequenos erram e podem distorcer o que foi dito. Por isso a tela diz que é um apoio e mostra
  de quais sessões veio. Se um resumo sair errado, o erro passa para o seguinte. "Gerar de novo" não
  resolve isso, porque usa o mesmo resumo anterior. Se isso virar problema, a próxima versão pode
  gerar o resumo só a partir das sessões, sem usar o anterior.
- A instalação ganha um passo: instalar o Ollama e baixar o modelo (`docs/preparo.md`). No
  empacotamento, o Ollama continua um programa separado.
