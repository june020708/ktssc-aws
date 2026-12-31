import { type FormEvent, useEffect, useRef, useState } from "react";
import { comparison, notChosen, quote, result } from "./sample";

type Step = "home" | "compare" | "ask" | "checking" | "approve" | "paying" | "done" | "ended";
type Message = { role: "bot" | "user"; text: string };
type Mark = "pass" | "mine" | "wait" | "none";

const SERVER_STATUS = {
  checking: "서버 확인 중…",
  ok: "서버 연결됨",
  error: "서버 연결 안 됨",
};

const WORK = {
  checking: [
    "판매처를 찾고 있어요",
    "할인과 배송비를 계산하고 있어요",
    "요청하신 조건과 대조하고 있어요",
  ],
  paying: [
    "주문서가 승인 내용과 같은지 확인하고 있어요",
    "결제를 한 번만 요청하고 있어요",
    "결제와 주문 기록을 확인하고 있어요",
  ],
};

const BUY = "무향 물티슈를 2만 원 안으로 사 줘";
const COMPARE = "무향 물티슈 6팩 가격만 비교해 줘";
const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

async function checkServer(): Promise<"ok" | "error"> {
  try {
    const response = await fetch(`${apiBase}/health`, { signal: AbortSignal.timeout(5000) });
    const body = await response.json();
    return response.ok && body.status === "ok" ? "ok" : "error";
  } catch {
    return "error";
  }
}

// "16팩"을 "6팩"으로 읽지 않도록 숫자 전체를 본다.
function readPacks(text: string): number | null {
  const found = text.match(/(\d+)\s*팩/) ?? text.match(/^(\d+)$/);
  return found ? Number(found[1]) : null;
}

const ICONS = {
  check: "M3 8.5l3.5 3.5L13 4.5",
  question: "M5.5 6a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1.8-1.1 1.6M8 12.8v.1",
  dash: "M4 8h8",
  up: "M8 13V3M3.5 7.5L8 3l4.5 4.5",
  plus: "M8 3v10M3 8h10",
};

function Icon({ name, size = 14 }: { name: keyof typeof ICONS; size?: number }) {
  return (
    <svg className="icon" aria-hidden="true" width={size} height={size} viewBox="0 0 16 16">
      <path d={ICONS[name]} />
    </svg>
  );
}

function Stage({ name, mark, text }: { name: string; mark: Mark; text: string }) {
  return (
    <div className="stage">
      <span className="stage-name">{name}</span>
      <span className={`stage-state ${mark}`}>
        {mark === "wait" ? (
          <span className="spin" aria-hidden="true" />
        ) : (
          <span className="stamp">
            <Icon
              name={mark === "none" ? "dash" : text === "승인 대기" ? "question" : "check"}
              size={11}
            />
          </span>
        )}
        {text}
      </span>
    </div>
  );
}

function Stages({ step }: { step: Step }) {
  const approved = step === "paying" || step === "done";
  return (
    <div className="stages" role="group" aria-label="3단계 검증">
      {step === "checking" ? (
        <Stage name="상품 검증" mark="wait" text="확인 중" />
      ) : step === "ask" ? (
        <Stage name="상품 검증" mark="none" text="검증 전" />
      ) : (
        <Stage name="상품 검증" mark="pass" text="통과" />
      )}
      {approved ? (
        <Stage name="내 승인" mark="mine" text="승인함" />
      ) : step === "approve" ? (
        <Stage name="내 승인" mark="mine" text="승인 대기" />
      ) : (
        <Stage name="내 승인" mark="none" text={step === "ended" ? "거절함" : "승인 전"} />
      )}
      {step === "done" ? (
        <Stage name="결과 확인" mark="pass" text="통과" />
      ) : step === "paying" ? (
        <Stage name="결과 확인" mark="wait" text="확인 중" />
      ) : (
        <Stage name="결과 확인" mark="none" text={step === "ended" ? "결제 안 함" : "검증 전"} />
      )}
    </div>
  );
}

function Progress({ lines, tick }: { lines: string[]; tick: number }) {
  return (
    <ul className="progress" role="status">
      {lines.slice(0, tick + 1).map((line, i) => (
        <li key={line}>
          {i < tick ? <Icon name="check" /> : <span className="spin" aria-hidden="true" />}
          {line}
        </li>
      ))}
    </ul>
  );
}

function Rows({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="rows">
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function App() {
  const [server, setServer] = useState<keyof typeof SERVER_STATUS>("checking");
  const [step, setStep] = useState<Step>("home");
  const [tick, setTick] = useState(0);
  const [messages, setMessages] = useState<Message[]>([]);
  const [notes, setNotes] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const approvedRef = useRef(false);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  async function check() {
    setServer("checking");
    setServer(await checkServer());
  }

  useEffect(() => {
    void check();
  }, []);

  // 예시 진행 표시. 서버가 생기면 시간이 아니라 서버가 준 상태로 바꾼다.
  useEffect(() => {
    if (step !== "checking" && step !== "paying") return;
    const timer = setTimeout(
      () => {
        if (tick + 1 < WORK[step].length) setTick(tick + 1);
        else setStep(step === "checking" ? "approve" : "done");
      },
      step === "checking" ? 700 : 1500,
    );
    return () => clearTimeout(timer);
  }, [step, tick]);

  // 단계가 바뀌면 새 제목부터 읽을 수 있게 한다.
  useEffect(() => {
    titleRef.current?.focus({ preventScroll: true });
    titleRef.current?.scrollIntoView({ block: "start" });
  }, [step]);

  useEffect(() => {
    if (notes.length > 0) bottomRef.current?.scrollIntoView({ block: "end" });
  }, [notes]);

  function go(next: Step) {
    setTick(0);
    setNotes([]);
    setStep(next);
  }

  function restart() {
    approvedRef.current = false;
    setMessages([]);
    setInput("");
    go("home");
  }

  function note(text: string, reply: string) {
    setNotes((prev) => [...prev, { role: "user", text }, { role: "bot", text: reply }]);
  }

  // 말을 이해하는 일은 나중에 서버가 한다. 지금은 예시 상품으로 이어 주기만 한다.
  function request(text: string) {
    if (!text.includes("물티슈")) {
      note(text, "지금은 예시 상품인 무향 물티슈만 볼 수 있어요. 위의 예시 문장을 눌러 보세요.");
      return;
    }
    const packs = readPacks(text);
    if (packs !== null && packs !== 6) {
      note(text, "예시 데이터에는 6팩 주문만 있어요. 6팩으로 말해 주세요.");
      return;
    }
    const said: Message = { role: "user", text };
    if (/가격만|비교/.test(text)) {
      setMessages([said]);
      go("compare");
    } else if (packs === 6) {
      setMessages([said]);
      go("checking");
    } else {
      setMessages([said, { role: "bot", text: "몇 팩을 살까요?" }]);
      go("ask");
    }
  }

  function answerPacks(text: string) {
    const packs = readPacks(text);
    if (packs === 6) {
      setMessages((prev) => [...prev, { role: "user", text }]);
      go("checking");
    } else if (packs === null) {
      note(text, "수량을 아직 몰라요. 몇 팩인지 숫자로 알려 주세요.");
    } else {
      note(text, "예시 데이터에는 6팩 주문만 있어요. 6팩으로 답해 주세요.");
    }
  }

  function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text) return;
    setInput("");
    if (step === "home" || step === "compare") request(text);
    else if (step === "ask") answerPacks(text);
    else if (step === "checking") note(text, "상품을 확인하고 있어요. 잠시만 기다려 주세요.");
    else if (step === "approve")
      note(text, "채팅으로는 결제되지 않아요. 구매하려면 승인 버튼을 눌러 주세요.");
    else if (step === "paying") note(text, "결제 결과를 확인하고 있어요. 다시 결제하지 마세요.");
    else note(text, "이 주문은 끝났어요. 새로 사려면 새 대화를 눌러 주세요.");
  }

  function approve() {
    // 빠르게 두 번 눌러도 한 번만 넘어간다. 진짜 중복 방지는 서버가 한다.
    if (step !== "approve" || approvedRef.current) return;
    approvedRef.current = true;
    go("paying");
  }

  function reject() {
    if (step !== "approve" || approvedRef.current) return;
    go("ended");
  }

  return (
    <div className="app">
      <header className="top">
        <svg className="logo" aria-hidden="true" width="34" height="34" viewBox="0 0 34 34">
          <circle cx="17" cy="16" r="15" />
          <path d="M4 32l3-9 7 6z" />
          <path className="logo-check" d="M11 16.5l4.200 4.200L23.500 12" />
        </svg>
        <div className="brand">
          <h1>결제 비서</h1>
          <p>모의 결제라 실제 돈은 나가지 않아요</p>
        </div>
        <button
          type="button"
          className="round"
          aria-label="새 대화"
          onClick={restart}
          disabled={step === "paying"}
        >
          <Icon name="plus" size={20} />
        </button>
      </header>

      <div className="notice">
        <span>예시 데이터로 만든 화면이에요</span>
        <span role="status">{SERVER_STATUS[server]}</span>
        {server === "error" && (
          <button type="button" onClick={check}>
            다시 확인
          </button>
        )}
      </div>

      {step !== "home" && step !== "compare" && <Stages step={step} />}

      <main className={step === "home" ? "home" : undefined}>
        {messages.map((m, i) => (
          <p key={i} className={m.role}>
            {m.text}
          </p>
        ))}

        {step === "home" && (
          <section className="intro">
            <h2>무엇을 사 드릴까요?</h2>
            <p>가격과 조건을 비교해 드려요. 결제는 승인하신 주문만 한 번 해요.</p>
            <button type="button" className="pill" onClick={() => request(BUY)}>
              {BUY}
            </button>
            <button type="button" className="pill" onClick={() => request(COMPARE)}>
              {COMPARE}
            </button>
          </section>
        )}

        {step === "compare" && (
          <>
            <h2 ref={titleRef} tabIndex={-1}>
              6팩 기준으로 네 곳을 비교했어요.
            </h2>
            <ul className="card list">
              {comparison.map((item) => (
                <li key={item.seller}>
                  <span>
                    <strong>{item.seller}</strong>
                    <small>{item.detail}</small>
                  </span>
                  <strong>{item.total}</strong>
                </li>
              ))}
            </ul>
            <p>가격만 알아봤고, 주문은 하지 않았어요.</p>
          </>
        )}

        {step === "ask" && (
          <div className="choices">
            <button type="button" className="pill" onClick={() => answerPacks("6팩")}>
              6팩
            </button>
            <p className="hint">아래에 직접 적어도 돼요. 예: 80매짜리 정확히 6팩</p>
          </div>
        )}

        {step === "checking" && <Progress lines={WORK.checking} tick={tick} />}

        {step === "approve" && (
          <>
            <h2 ref={titleRef} tabIndex={-1}>
              이대로 결제할까요?
            </h2>
            <p>{quote.reason}</p>
            <section className="card" aria-label="승인할 주문">
              <h3>{quote.name}</h3>
              <p className="total">{quote.total}</p>
              <Rows
                rows={[
                  ["판매처", quote.seller],
                  ["구성", quote.bundle],
                ]}
              />
              <table>
                <thead>
                  <tr>
                    <th scope="col">조건</th>
                    <th scope="col">요청</th>
                    <th scope="col">실제</th>
                    <th scope="col">판정</th>
                  </tr>
                </thead>
                <tbody>
                  {quote.checks.map((c) => (
                    <tr key={c.name}>
                      <th scope="row">{c.name}</th>
                      <td>{c.wanted}</td>
                      <td>{c.actual}</td>
                      <td className="ok">
                        <Icon name="check" /> 통과
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Rows rows={quote.price.map((p) => [p.name, p.amount])} />
              <div className="sum">
                <span>최종 금액</span>
                <span>{quote.total}</span>
              </div>
              <p className="hint">
                승인하면 5분 동안 한 번만 쓸 수 있어요. 그 사이 조건이 바뀌면 다시 여쭤봐요.
              </p>
              <button type="button" className="pill center" onClick={reject}>
                거절
              </button>
            </section>
            <section>
              <h3>고르지 않은 상품</h3>
              <ul className="list">
                {notChosen.map((item) => (
                  <li key={item.seller}>
                    <span>{item.seller}</span>
                    <span>{item.total}</span>
                    <strong>{item.reason}</strong>
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}

        {step === "paying" && (
          <>
            <h2 ref={titleRef} tabIndex={-1}>
              승인하신 주문을 결제하고 있어요.
            </h2>
            <Progress lines={WORK.paying} tick={tick} />
            <section className="shop" aria-label="모의 결제 화면">
              <div className="shop-top">
                <strong>{quote.seller} 모의 쇼핑몰</strong>
                <span>보기 전용</span>
              </div>
              <div className="shop-body">
                <h3>주문서</h3>
                <div>
                  <strong>{quote.name}</strong>
                  <p className="hint">{quote.bundle}</p>
                </div>
                <Rows rows={[["결제 수단", "모의 결제"]]} />
                <div className="sum">
                  <span>최종 금액</span>
                  <span>{quote.total}</span>
                </div>
                <p className="shop-state">
                  {["주문서 확인 중", "결제 요청 중", "결제 결과 확인 중"][tick]}
                </p>
              </div>
            </section>
          </>
        )}

        {step === "done" && (
          <>
            <h2 ref={titleRef} tabIndex={-1}>
              {quote.total} 결제와 주문이 완료됐습니다. 주문번호는{" "}
              <span className="nowrap">{result.orderId}입니다.</span>
            </h2>
            <section className="card" aria-label="결과 확인">
              <h3>세 기록이 모두 같아요</h3>
              <table>
                <thead>
                  <tr>
                    <th scope="col">항목</th>
                    <th scope="col">승인</th>
                    <th scope="col">결제</th>
                    <th scope="col">주문</th>
                  </tr>
                </thead>
                <tbody>
                  {result.records.map((r) => (
                    <tr key={r.name}>
                      <th scope="row">{r.name}</th>
                      <td>{r.approved}</td>
                      <td>{r.paid}</td>
                      <td>{r.ordered}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Rows
                rows={[
                  ["주문번호", result.orderId],
                  ["상품", quote.name],
                  ["구성", quote.bundle],
                ]}
              />
            </section>
          </>
        )}

        {step === "ended" && (
          <h2 ref={titleRef} tabIndex={-1}>
            구매를 중단했어요. 결제된 금액은 없어요.
          </h2>
        )}

        {(step === "done" || step === "ended") && (
          <button type="button" className="pill center" onClick={restart}>
            처음부터 다시 하기
          </button>
        )}

        <div className="notes" aria-live="polite">
          {notes.map((m, i) => (
            <p key={i} className={m.role}>
              {m.text}
            </p>
          ))}
        </div>
        <div ref={bottomRef} />
      </main>

      {step === "approve" && (
        <div className="approve">
          <div>
            <small>
              {quote.seller} · {quote.name} · {quote.packs}
            </small>
            <strong>{quote.total}</strong>
          </div>
          <button type="button" onClick={approve}>
            승인
          </button>
        </div>
      )}

      <form onSubmit={send}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={step === "home" ? "사고 싶은 것을 말해 주세요" : "메시지 입력"}
          aria-label="비서에게 보낼 메시지"
          autoComplete="off"
        />
        <button className="round" aria-label="보내기" disabled={!input.trim()}>
          <Icon name="up" size={18} />
        </button>
      </form>
    </div>
  );
}
