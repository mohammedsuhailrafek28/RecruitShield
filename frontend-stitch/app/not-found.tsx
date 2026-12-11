import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-gutter-lg p-section">
      <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">404</span>
      <h1 className="font-display text-display-md">This path does not hold up.</h1>
      <p className="font-body text-body-md text-light-on-surface-variant">The page you asked for does not exist.</p>
      <Link href="/app" className="font-label text-label-lg text-light-primary hover:underline">Go to the investigation workspace →</Link>
    </main>
  );
}
