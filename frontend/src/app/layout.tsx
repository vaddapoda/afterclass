import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Afterclass — Keep learning after class",
  description:
    "A source-grounded learning workspace for lecture recordings, transcripts, and study material.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className="h-full antialiased"
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
