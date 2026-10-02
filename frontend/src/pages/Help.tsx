// Perguntas frequentes. Abre com ou sem login (em /ajuda).
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useContactEnabled } from './Contact'

const FAQ: { q: string; a: ReactNode }[] = [
  {
    q: 'Qual a diferença entre dia fixo, revezamento e "quando precisar"?',
    a: (
      <>
        <p><strong>Dia fixo</strong>: cada pessoa tem os seus dias da semana, sempre os mesmos (ex.: limpeza geral, cada um com um ou mais dias). Em <em>Ajustes → Seus dias de limpeza</em>, marque quantos quiser.</p>
        <p><strong>Revezamento</strong>: a tarefa passa de uma pessoa para a próxima, numa ordem (ex.: fim de semana, banheiro, lixo). Depois do último, volta para o primeiro.</p>
        <p><strong>Quando precisar</strong>: a tarefa não tem dia (ex.: comprar papel higiênico, trocar o filtro). Quem fizer aperta <em>Eu fiz</em> na tela Hoje, e a vez sugerida passa para quem fez menos nos últimos 30 dias. Errou? Dá para desfazer em até 24 horas.</p>
        <p>Em <em>Ajustes → Tarefas da casa</em> aparecem as próximas vezes de cada tarefa, com nome.</p>
      </>
    ),
  },
  {
    q: 'Não vou conseguir limpar no meu dia. E agora?',
    a: (
      <>
        <p>Abra o dia da limpeza. Você tem três caminhos:</p>
        <ul>
          <li><strong>Mudar o dia só nesta semana</strong> ("Não vai dar neste dia?"): passa para um dia livre da mesma semana, em que ninguém tem essa tarefa. Na semana seguinte, volta ao normal.</li>
          <li><strong>Pedir que alguém cubra</strong> ("Pedir troca" → cobrir): para uma pessoa ou aberto para a casa. Quem aceitar fica com o dia, e o app registra quem cobriu quem.</li>
          <li><strong>Trocar de dia</strong> com alguém: você assume um dia da outra pessoa, e ela o seu.</li>
        </ul>
      </>
    ),
  },
  {
    q: 'Vou viajar. Preciso sair do apartamento?',
    a: (
      <p>
        Não. Em <em>Ajustes → Vai viajar?</em>, marque a saída e a volta (ou "ainda não sei quando volta"). Enquanto você estiver fora, seus
        dias saem da escala e os revezamentos giram entre quem ficou. Na volta, você entra de novo nos ciclos sozinho. Se voltar antes, use
        "Já voltou".
      </p>
    ),
  },
  {
    q: 'Os apontamentos são mesmo anônimos? Quem vê?',
    a: (
      <>
        <p>Depende do que o apartamento escolheu (em <em>Ajustes → Apartamento</em>):</p>
        <ul>
          <li>
            <strong>Anônimos</strong>: o app <strong>não guarda quem escreveu</strong>, nem para o admin, nem no banco de dados. Os apontamentos
            do dia aparecem todos juntos num horário combinado, para ninguém deduzir o autor pela hora. Só existem em apartamentos com 3 moradores
            ou mais.
          </li>
          <li><strong>Com nome</strong>: aparece quem escreveu, na hora.</li>
        </ul>
        <p>Todos os moradores veem os apontamentos. Quem estava na vez pode responder, e o admin pode esconder um apontamento ofensivo.</p>
      </>
    ),
  },
  {
    q: 'Como entro num apartamento?',
    a: (
      <p>
        Peça o <strong>código de convite</strong> para quem administra o apartamento e use em "Entrar num apartamento", na tela inicial. Alguns
        apartamentos pedem aprovação: aí você vê "Esperando aprovação" até o admin aceitar. Um apartamento trancado não aceita ninguém novo.
      </p>
    ),
  },
  {
    q: 'Quem pode mudar a escala?',
    a: (
      <p>
        Quem administra o apartamento cria e edita as tarefas e pode ajustar um dia específico (passar para outra pessoa, cancelar num
        feriado). Nas tarefas de dia fixo, cada morador pode escolher o próprio dia, se o admin deixar. Mudanças valem de hoje em diante:
        o passado da escala não muda.
      </p>
    ),
  },
  {
    q: 'Esqueci minha senha ou não recebi o e-mail.',
    a: (
      <p>
        Na tela de entrar, use "Esqueci minha senha": chega um link que vale por 1 hora e só funciona uma vez. Se o e-mail não chegar, confira
        o spam e se o endereço está certo. Se continuar sem chegar, fale com quem mantém o app: o envio de e-mails pode não estar configurado.
      </p>
    ),
  },
  {
    q: 'Como saio do apartamento ou excluo minha conta?',
    a: (
      <>
        <p><strong>Sair do apartamento</strong>: no fim de <em>Ajustes</em>. Você sai da escala a partir de hoje e o código de convite muda.</p>
        <p>
          <strong>Excluir a conta</strong>: na tela inicial, em <em>Minha conta</em>. Você sai de todos os apartamentos e seu nome e e-mail
          são apagados; nas escalas antigas, seus dias aparecem como "Conta excluída".
        </p>
        <p>Se você for o único admin de um apartamento com outros moradores, passe a administração para alguém antes.</p>
      </>
    ),
  },
]

export default function Help() {
  const navigate = useNavigate()
  const contact = useContactEnabled()
  return (
    <main className="shell stack-lg">
      <header className="topbar">
        <span className="brand">Quem limpa hoje?</span>
        <button type="button" className="btn ghost sm" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/'))}>
          Voltar
        </button>
      </header>
      <h1>Perguntas frequentes</h1>
      <div className="stack">
        {FAQ.map(({ q, a }) => (
          <details key={q} className="panel faq">
            <summary>{q}</summary>
            <div className="stack" style={{ marginTop: 10, gap: 8 }}>{a}</div>
          </details>
        ))}
      </div>
      <p className="muted small">
        Não achou o que procurava?{' '}
        {contact.data?.enabled
          ? <Link to="/sugestoes">Mande uma mensagem</Link>
          : 'Fale com quem administra o seu apartamento.'}
      </p>
    </main>
  )
}
