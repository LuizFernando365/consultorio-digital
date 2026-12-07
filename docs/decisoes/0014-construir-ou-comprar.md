# 0014 — Construir ou comprar

**Data:** 2026-12-07 · **Status:** aceita. Falta confirmar com a terapeuta a pergunta 7 da Fase 0
(ver [fase0-respostas.md](../fase0-respostas.md)).

## Contexto
Já existem sistemas prontos de prontuário para terapeutas, com nuvem, backup e suporte. O plano pede
comparar 3 deles com a opção de construir, por escrito, antes de seguir. Esta comparação foi feita
depois do sistema começar a ser construído, então ela confere a decisão em vez de tomá-la do zero.

## Comparação
Preços publicados em novembro de 2026, por profissional e por mês, com plano mensal. Eles mudam com
frequência: confirmar nos sites antes de qualquer decisão.

| | iClinic | Amplimed | Oi Clinic | Construir (este projeto) |
|---|---|---|---|---|
| **Tipo** | Grande, para clínicas e consultórios | Intermediário, com IA | Barato, para autônomos | Sistema próprio |
| **Preço** | R$ 99 a R$ 299 | A partir de R$ 89 (IA cobrada à parte) | Grátis ou R$ 19,90 a R$ 29,90 | R$ 0 de mensalidade |
| **Em 5 anos** | R$ 5.940 a R$ 17.940 | R$ 5.340 ou mais | R$ 0 a R$ 1.794 | R$ 0, mais o tempo de quem desenvolve |
| **Onde ficam os dados** | Na nuvem da empresa | Na nuvem da empresa | Na nuvem da empresa | No notebook dela, com backup criptografado no Drive dela |
| **Sem internet** | Não funciona | Não funciona | Não funciona | Funciona |
| **Ditado / IA** | Depende do plano | Transcrição por IA na nuvem | Não encontrado | Whisper e Ollama no próprio notebook |
| **Migração do papel** | Digitação manual ou importação | Digitação manual ou importação | Digitação manual | Ditado lendo a folha, com data antiga e anexo da foto |
| **Suporte e manutenção** | Da empresa | Da empresa | Da empresa | Do autor: depende dele estar disponível |
| **Segurança** | Responsabilidade da empresa (contrato) | Responsabilidade da empresa (contrato) | Responsabilidade da empresa (contrato) | Responsabilidade do autor e da instalação (checklist) |

Fontes: [iClinic: planos e preços](https://agenciadomedico.com.br/iclinic-tudo-o-que-voce-precisa-saber/),
[preços de prontuário eletrônico 2026](https://auraclinic.ai/guias/melhor-prontuario-eletronico),
[Oi Clinic](https://oiclinic.com.br/), [faixa de preços do setor](https://bydoctor.com.br/software-medico).

## Decisão
**Construir**, pelos motivos que o plano já previa:
1. **Os dados ficam no computador dela.** Nenhum prontuário vai para a nuvem de uma empresa, e a IA
   (ditado e preparação) roda localmente. Os sistemas prontos guardam tudo na nuvem, e os que
   transcrevem áudio fazem isso fora do computador.
2. **A migração do papel por ditado** (ela lê a folha em voz alta) foi pensada para o caso dela. Nos
   sistemas prontos, migrar anos de fichas seria digitar tudo.
3. **O projeto é aprendizado e portfólio** do autor. Um sistema pronto não ensinaria nem mostraria isso.

## O que pesa contra (e como foi tratado)
- **Suporte depende do autor.** Mitigação: guia de instalação, kit de emergência testado, backup diário
  e restauração documentada. Se o autor não estiver disponível, os dados continuam acessíveis pelo backup.
- **A segurança é responsabilidade nossa.** Mitigação: banco criptografado, login, log de acesso, disco
  criptografado e o checklist obrigatório antes de entrar dado real.
- **O Oi Clinic é barato.** Pelo preço, ele seria a escolha se ela preferir não depender do autor e
  aceitar os dados na nuvem.

## Se a resposta 7 for "prefiro um sistema pronto"
O projeto vira implantação, migração e automações em cima do sistema escolhido. O que já foi construído
continua valendo como portfólio, com dados fictícios.
