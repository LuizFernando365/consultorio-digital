# 0005 — Log de acesso e redefinição de senha esquecida

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Requisito 8 do v1: log de acesso simples. O ADR 0004 deixou pendente o caso "esqueci a senha":
sem ele, a terapeuta ficaria sem acesso aos próprios prontuários.

## Decisões

### Log de acesso
- **Tabela `registroacesso`**, no mesmo banco criptografado: `quando` (UTC), `evento` e `detalhe`.
- **Só eventos de login:** primeiro acesso, entrada, senha errada, saída, bloqueio por inatividade
  e senha redefinida. **Nenhum dado de paciente e nenhuma senha** (nem a digitada errada) vai para o log.
- **Não registra cada tela aberta.** O sistema tem uma usuária só, então "quem abriu o prontuário
  de fulano" seria sempre ela. O que interessa é saber **quando o sistema foi aberto** e se alguém
  tentou senhas.
- **O log nunca é apagado nem editado.** Não há tela nem rota para isso.
- **Bloqueio registrado uma vez só**, venha ele do relógio da página ou do servidor: as sessões
  lembram os códigos vencidos até o navegador passar por `/entrar?motivo=expirou`. Um código
  inventado ou de antes de o sistema reiniciar não gera registro.
- **Tela "Log de acesso"** (ícone de escudo no pé do menu) com os últimos 200 eventos. Ao lado:
  - o **acesso anterior a este**: se a terapeuta não reconhece aquela data, alguém entrou;
  - a contagem dos últimos 30 dias.

### Redefinir senha esquecida
- **Script local** `python -m scripts.redefinir_senha`. Pede a nova senha duas vezes sem mostrar
  na tela (`getpass`), com até 3 tentativas.
- **É seguro porque exige o computador:** o script precisa da chave do banco (`.env`). Quem só tem
  o navegador não consegue usar.
- **Não mexe nos prontuários:** a senha de login não é a chave que criptografa o banco.
- **Fica no log** como "Senha redefinida — pelo script de redefinição".
- Não existe "pergunta secreta" nem recuperação por e-mail: o sistema é offline de propósito.

## Fica para depois
- **Empacotamento (PyInstaller):** o script precisa virar um atalho ou opção do executável,
  senão a terapeuta não consegue rodá-lo sem o Python.
- **Trocar a senha pela tela**, sabendo a atual.
- **Bloqueio temporário após várias senhas erradas.** Hoje elas ficam visíveis no log.
  Reavaliar se o log mostrar tentativas.
