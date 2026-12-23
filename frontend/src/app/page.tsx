import { LecturesWorkspace } from "@/components/lectures-workspace";

export default function Home() {
  return (
    <main className="min-h-screen bg-[#f7f5f0] text-[#24211d]">
      <header className="border-b border-[#ded9d0] bg-[#f7f5f0]/95">
        <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-6 px-5 py-5 sm:px-8 lg:px-10">
          <a href="#library" className="group flex items-baseline gap-3">
            <span className="inline-flex h-7 w-7 items-center justify-center bg-[#a75a3b] font-serif text-lg text-[#fffdf8]">A</span>
            <span className="font-serif text-2xl tracking-[-0.05em] text-[#24211d]">Afterclass</span>
          </a>
          <nav className="hidden items-center gap-6 text-xs font-semibold uppercase tracking-[0.13em] text-[#625d54] sm:flex" aria-label="Main navigation">
            <a className="hover:text-[#a75a3b]" href="#library">Library</a>
            <a className="hover:text-[#a75a3b]" href="#upload">Add lecture</a>
          </nav>
          <a href="#upload" className="bg-[#24211d] px-3 py-2 text-xs font-semibold uppercase tracking-[0.12em] text-[#fffdf8] transition-colors hover:bg-[#a75a3b]">Add lecture</a>
        </div>
      </header>
      <div className="mx-auto w-full max-w-7xl px-5 py-10 sm:px-8 lg:px-10 lg:py-14">
        <LecturesWorkspace />
      </div>
    </main>
  );
}
