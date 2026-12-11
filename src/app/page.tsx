// "/" is rewritten to the BriefReady app (public/index.html) in next.config.ts, so this page is only a fallback.
export default function HomePage() {
  return (
    <main>
      <p>BriefReady preview host. The app is served at /index.html.</p>
    </main>
  );
}
