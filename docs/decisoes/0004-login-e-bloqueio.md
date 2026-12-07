# 0004 — Login com senha e bloqueio por inatividade

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Requisito 7 do v1: login com senha (Argon2 ou bcrypt) e bloqueio por inatividade.
Até aqui, qualquer pessoa que abrisse `localhost:8000` no notebook via todos os prontuários.
O sistema tem **uma usuária só** e roda num único processo local.

## Decisões
- **Argon2id** (biblioteca `argon2-cffi`), não bcrypt. É o algoritmo recomendado hoje para senhas,
  não tem o limite de 72 bytes do bcrypt (frases longas valem inteiras) e a biblioteca avisa quando
  os parâmetros ficarem antigos: no login seguinte o hash é refeito automaticamente.
- **Só o hash fica no banco** (tabela `usuaria`). A senha nunca é gravada nem aparece em log.
- **Primeiro acesso cria a senha.** Sem usuária cadastrada, o sistema abre a tela "Primeiro acesso"
  (nome + senha de no mínimo 8 caracteres, repetida). Depois que existe uma usuária, essa tela
  **nunca** troca a senha; ela só redireciona para "Entrar".
- **Protegido por padrão.** Um middleware (o "porteiro") barra toda rota sem login. As únicas
  livres são `/entrar`, `/primeiro-acesso`, `/saude` e `/static/`. Rota nova já nasce protegida.
- **Sessão na memória do servidor, não no banco.** O login gera um código aleatório
  (`secrets.token_urlsafe(32)`) guardado num cookie `httponly` e `samesite=strict`. Fechar o
  sistema encerra todas as sessões, e "Sair" invalida o código no servidor, não só no navegador.
  Não precisa de biblioteca extra (como `itsdangerous`).
- **Bloqueio após 15 minutos sem uso** (ajustável por `CONSULTORIO_MINUTOS_INATIVIDADE`), contado nos dois lados:
  - Servidor: código sem uso pelo limite deixa de valer.
  - Página: sem tecla, mouse ou toque pelo limite, a tela vai para "Sessão encerrada" e os dados
    somem da tela. Enquanto a usuária digita uma observação longa, a página avisa o servidor
    (`/sessao/renovar`) no máximo uma vez por minuto, e assim **ela não perde o texto no meio da escrita**.
- **Pedidos do HTMX** sem login recebem `401` com `HX-Redirect`, e a página inteira vai para o login
  (em vez de a tela de login aparecer dentro de um cartão).
- O nome da saudação passa a vir do cadastro (primeiro acesso). `CONSULTORIO_NOME_USUARIA` fica só
  como reserva enquanto não há usuária.

## Fica para depois
- **Esqueci a senha:** ainda não há como redefinir. A senha não é a chave do banco (essa fica no `.env`),
  então um script local de redefinição é possível sem perder dados. Deve entrar antes da entrega.
- **Trocar a senha** pela própria tela.
- **Limite de tentativas erradas:** o Argon2 já torna cada tentativa lenta, e o sistema só é
  acessível do próprio computador. Reavaliar junto com o log de acesso (requisito 8).
- **Log de acesso** (requisito 8): registrar entradas, saídas, senha errada e bloqueios.

## Consequências
- Os testes usam dois navegadores falsos: `cliente` (já logado) e `cliente_anonimo` (sem login).
- O texto não salvo na tela é perdido se a usuária ficar 15 minutos **sem tocar** no computador.
  Isso é intencional: um prontuário aberto numa mesa vazia é o risco que o bloqueio evita.
