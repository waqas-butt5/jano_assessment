'use client';

import { Header } from '@/components/Header';

export function BoothApp() {
  return (
    <>
      <Header mode="demo" aiUp={false} />
      <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8">
        <p>Nothing is recorded until consent is confirmed.</p>
      </main>
    </>
  );
}
