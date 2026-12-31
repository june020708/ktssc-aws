import { useEffect, useRef, useState } from 'react'

// 테스트용 가짜 응답. 나중에 백엔드가 생기면 이 함수만 fetch 호출로 바꾸면 됩니다.
async function getReply(text) {
  await new Promise((resolve) => setTimeout(resolve, 700))
  if (text.includes('안녕')) return '안녕하세요! 반가워요.'
  if (text.includes('시간')) return `지금은 ${new Date().toLocaleTimeString('ko-KR')}이에요.`
  return `"${text}"라고 하셨네요. 지금은 테스트 응답이에요.`
}

export default function App() {
  const [messages, setMessages] = useState([
    { role: 'bot', text: '안녕하세요! 무엇을 도와드릴까요?' },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, loading])

  async function send(e) {
    e.preventDefault()
    const text = input.trim()
    if (!text || loading) return

    setInput('')
    setMessages((prev) => [...prev, { role: 'user', text }])
    setLoading(true)
    try {
      const reply = await getReply(text)
      setMessages((prev) => [...prev, { role: 'bot', text: reply }])
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: 'bot', text: '응답을 가져오지 못했어요. 다시 시도해 주세요.' },
      ])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="chat">
      <header>챗봇 테스트</header>

      <main aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.text}
          </div>
        ))}
        {loading && <div className="bubble bot muted">입력 중…</div>}
        <div ref={bottomRef} />
      </main>

      <form onSubmit={send}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="메시지를 입력하세요"
          aria-label="메시지"
          autoFocus
        />
        <button disabled={!input.trim() || loading}>전송</button>
      </form>
    </div>
  )
}
