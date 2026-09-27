import { Cpu, ShieldCheck, WifiOff } from "lucide-react";
import { ChatPanel } from "../components/ChatPanel";
import { Card, PageHeader } from "../components/ui";
import { useApi } from "../lib/api";
import type { Meta } from "../lib/types";

export default function AssistantPage() {
  const meta = useApi<Meta>("/meta");
  const llm = meta.data?.llm;
  return (
    <>
      <PageHeader title="PRISM assistant" subtitle="Ask about the portfolio, or name a project ID (e.g. “Why is PRJ-00052 at risk?”) to switch to project scope." />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Conversation">
          <ChatPanel height={560} suggestions={[
            "Which projects need attention first?", "What are the most common bottlenecks?", "Which sector is riskiest?",
            "How many projects have 3-month warnings?", "Give me a portfolio summary",
          ]} />
        </Card>
        <div className="space-y-4">
          <Card title="How answers are produced">
            <ol className="list-decimal space-y-2 pl-4 text-sm text-slate-700">
              <li><b>Evidence Packager</b> assembles citable facts (E1…En) from the pipeline — risk scores, drivers, forecasts, analogues, remarks.</li>
              <li><b>Local LLM</b> ({llm?.model ?? "Qwen 2.5 3B"} via Ollama) writes the answer using only that evidence, citing each fact.</li>
              <li><b>Grounding Validator</b> checks every number and citation against the evidence; one corrective retry, then a deterministic evidence-composed answer.</li>
            </ol>
          </Card>
          <Card title="Runtime status">
            <div className="space-y-2 text-sm">
              <div className="flex items-center gap-2">
                {llm?.available ? <Cpu className="h-4 w-4 text-green-600" /> : <WifiOff className="h-4 w-4 text-slate-400" />}
                {llm?.available ? `Ollama online — ${llm.model}` : `LLM offline: ${llm?.reason ?? "unknown"}`}
              </div>
              {!llm?.available && <p className="muted">Answers still work: they are composed directly from the evidence package. Start Ollama and run <code>ollama pull {llm?.model ?? "qwen2.5:3b"}</code> for fluent LLM answers.</p>}
              <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-700" /> Project data never leaves this deployment (air-gap ready).</div>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
