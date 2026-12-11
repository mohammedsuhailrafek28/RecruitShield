"use client";

import { useCase } from "@/components/CaseContext";
import { ProcessingView, WorkspaceView } from "@/components/CaseViews";

export default function CasePage() {
  const { inv, elapsed, reconnecting } = useCase();
  if (inv?.status === "completed" && inv.risk) return <WorkspaceView inv={inv} />;
  return <ProcessingView inv={inv} elapsed={elapsed} reconnecting={reconnecting} />;
}
