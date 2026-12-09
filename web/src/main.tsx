import { ArrowUp, BaggageClaim, CalendarClock, Moon, Plane, Plus, Sun, Ticket, X } from "lucide-react"
import { Toggle } from "radix-ui"
import { useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { createRoot } from "react-dom/client"
import { Conversation, ConversationContent, ConversationScrollButton } from "@/components/ai-elements/conversation"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"
import "./index.css"

type Answer = { answer: string; sources: string[]; source_titles?: Record<string, string>; follow_up_questions?: string[]; context_question?: string | null }
type Message = { role: "user" | "assistant"; text: string; sources?: string[]; sourceTitles?: Record<string, string> }

const suggestions = [
  { label: "Baggage fees", detail: "What does an extra bag cost?", icon: BaggageClaim },
  { label: "Online check-in", detail: "When does online check-in open?", icon: CalendarClock },
  { label: "Booking changes", detail: "How do I change my booking?", icon: Ticket },
]

function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const [dark, setDark] = useState(() => window.matchMedia("(prefers-color-scheme: dark)").matches)
  const [pending, setPending] = useState(false)
  const [followUps, setFollowUps] = useState<string[]>([])
  const [error, setError] = useState("")
  const request = useRef<AbortController | null>(null)
  const previousQuestion = useRef<string | null>(null)
  const composer = useRef<HTMLTextAreaElement>(null)

  async function send(text: string) {
    const message = text.trim()
    if (!message || request.current) return
    setInput("")
    setError("")
    setMessages(previous => [...previous, { role: "user", text: message }])
    const choice = message.toLowerCase().replace(/[.!?]+$/, "").trim()
    if (followUps.length && ["yes", "y", "yeah", "yep"].includes(choice)) {
      setMessages(previous => [...previous, { role: "assistant", text: "Please choose one of the options below." }])
      return
    }

    const query = /^[1-9]$/.test(choice) ? followUps[Number(choice) - 1] ?? message : message
    const controller = new AbortController()
    request.current = controller
    setPending(true)
    try {
      const response = await fetch("/help-assistant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, previous_question: previousQuestion.current }),
        signal: controller.signal,
      })
      const result = await response.json()
      if (!response.ok) {
        throw new Error(typeof result.detail === "string" ? result.detail : "Check your question and try again.")
      }
      const reply: Answer = result
      if (request.current !== controller) return
      setMessages(previous => [...previous, { role: "assistant", text: reply.answer, sources: reply.sources, sourceTitles: reply.source_titles }])
      setFollowUps(reply.follow_up_questions ?? [])
      previousQuestion.current = reply.context_question ?? null
    } catch (failure) {
      if (request.current === controller) {
        setError(failure instanceof Error ? failure.message : "Could not reach the assistant.")
        setInput(previous => previous || message)
      }
    } finally {
      if (request.current === controller) {
        request.current = null
        setPending(false)
      }
    }
  }

  function reset() {
    request.current?.abort()
    request.current = null
    setPending(false)
    setMessages([])
    setFollowUps([])
    previousQuestion.current = null
    setInput("")
    setError("")
    composer.current?.focus()
  }

  function stop() {
    request.current?.abort()
    request.current = null
    setPending(false)
    setError("Reply stopped.")
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send(input)
  }

  function handleKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send(input)
    }
  }

  return (
    <div data-theme={dark ? "dark" : "light"} className="flex h-dvh min-h-0 flex-col border-t-4 border-primary bg-background text-foreground">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex h-17 max-w-6xl items-center justify-between gap-4 px-4 sm:px-8">
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-primary text-white"><Plane size={19} aria-hidden="true" /></div>
            <span className="font-semibold tracking-tight">Travel Help Assistant</span>
          </div>
          <div className="flex items-center gap-2">
            <Toggle.Root asChild pressed={dark} onPressedChange={setDark} aria-label="Dark theme">
              <Button type="button" variant="ghost" size="icon">
                {dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
              </Button>
            </Toggle.Root>
            <Button type="button" variant="outline" onClick={reset}><Plus aria-hidden="true" /> New chat</Button>
          </div>
        </div>
      </header>

      <main className="mx-auto flex min-h-0 w-full max-w-4xl flex-1 flex-col px-4 sm:px-8">
        <Conversation className="min-h-0 flex-1" aria-label="Chat messages">
          <ConversationContent className={cn("mx-auto flex w-full max-w-3xl flex-col gap-5 px-0 py-6", !messages.length && "min-h-full justify-center")}>
            {!messages.length && (
              <div className="py-7">
                <p className="mb-3 text-sm font-semibold text-ring">Travel help</p>
                <h1 className="max-w-xl text-4xl leading-tight font-semibold tracking-tight sm:text-6xl">How can I help<br />with your flight?</h1>
                <p className="mt-4 text-muted-foreground">Ask about baggage, check-in, or managing your booking.</p>
                <div className="mt-8 grid gap-3 sm:grid-cols-3">
                  {suggestions.map(({ detail, icon: Icon, label }) => (
                    <button key={label} type="button" onClick={() => void send(detail)}
                      className="rounded-xl border border-border bg-card p-4 text-left transition-colors hover:border-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
                      <Icon className="mb-3 size-5 text-ring" aria-hidden="true" />
                      <span className="block text-sm font-semibold">{label}</span>
                      <span className="mt-1 block text-sm text-muted-foreground">{detail}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="flex flex-col gap-5">
              {messages.map((message, index) => (
                <article key={index} aria-label={message.role === "user" ? "You" : "Assistant"}
                  className={cn("max-w-[95%] rounded-2xl px-4 py-3 sm:max-w-[85%]", message.role === "user" ? "self-end bg-primary text-primary-foreground" : "self-start border border-border bg-card")}>
                  <p className="whitespace-pre-wrap break-words">{message.text}</p>
                  {!!message.sources?.length && (
                    <div className="mt-3 text-sm text-muted-foreground">
                      <span>Sources</span>
                      <ul className="space-y-1">
                        {message.sources.map(source => (
                          <li key={source}>
                            <a className="underline underline-offset-3 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
                              href={`/help-articles/${encodeURIComponent(source)}`} target="_blank" rel="noopener">
                              {message.sourceTitles?.[source] ?? source}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </article>
              ))}
            </div>
            {pending && <p role="status" className="text-sm text-muted-foreground">Looking up your question…</p>}
            {!pending && followUps.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {followUps.map((question, index) => <Button key={question} variant="outline" onClick={() => void send(question)}>{index + 1}. {question}</Button>)}
              </div>
            )}
          </ConversationContent>
          <ConversationScrollButton aria-label="Scroll to latest reply" />
        </Conversation>

        <form onSubmit={submit} className="mx-auto w-full max-w-3xl pb-4 pt-2 sm:pb-6">
          {error && <p role="alert" className="mb-2 text-sm text-destructive">{error}</p>}
          <div className="flex items-end gap-2 rounded-2xl border border-border bg-card p-2 shadow-sm focus-within:border-ring">
            <Textarea ref={composer} value={input} onChange={event => setInput(event.target.value)} onKeyDown={handleKey}
              aria-label="Ask a travel question" placeholder="Ask a travel question…" rows={1} maxLength={2000}
              className="max-h-36 min-h-10 resize-none border-0 bg-transparent shadow-none focus-visible:ring-0" />
            {pending
              ? <Button type="button" size="icon" variant="outline" onClick={stop} aria-label="Stop waiting for reply"><X aria-hidden="true" /></Button>
              : <Button type="submit" size="icon" disabled={!input.trim()} aria-label="Send message"><ArrowUp aria-hidden="true" /></Button>}
          </div>
          <p className="mt-2 text-center text-xs text-muted-foreground">Enter to send · Shift + Enter for a new line</p>
        </form>
      </main>
    </div>
  )
}

createRoot(document.getElementById("root")!).render(<App />)
