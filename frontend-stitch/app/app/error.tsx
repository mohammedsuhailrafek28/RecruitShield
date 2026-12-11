"use client";

import { Notice, btn } from "@/components/ui";

/** Route-level error boundary: shows a calm message, never a stack trace or server path. */
export default function AppError({ reset }: { error: Error; reset: () => void }) {
  return (
    <Notice kind="error" title="This screen could not be displayed"
      action={<button type="button" className={btn.secondary} onClick={reset}>Try again</button>}>
      An unexpected interface error occurred. Your investigations are stored by the backend and are not affected.
    </Notice>
  );
}
