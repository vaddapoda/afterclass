"use client";

import { useCallback, useRef, useState } from "react";
import { ApiError, type Lecture, uploadLecture } from "@/lib/api";
import { formatFileSize } from "@/lib/format";

const ALLOWED_EXTENSIONS = ["mp3", "wav", "m4a", "webm"] as const;
const MAX_UPLOAD_MB = 250;
const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;

interface AudioUploadProps {
  onUploaded: (lecture: Lecture) => void;
}

export function AudioUpload({ onUploaded }: AudioUploadProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [autoTranscribe, setAutoTranscribe] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [activeFileName, setActiveFileName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const validateFile = (file: File): string | null => {
    const parts = file.name.split(".");
    const ext = parts.length > 1 ? parts[parts.length - 1].toLowerCase() : "";
    if (!ALLOWED_EXTENSIONS.includes(ext as (typeof ALLOWED_EXTENSIONS)[number])) {
      return `Unsupported format "${ext ? `.${ext}` : "unknown"}". Please choose an MP3, WAV, M4A, or WebM file.`;
    }
    if (file.size === 0) {
      return "This file is empty. Please select a valid audio recording.";
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      return `File is too large (${formatFileSize(file.size)}). Maximum allowed size is ${MAX_UPLOAD_MB} MB.`;
    }
    return null;
  };

  const handleFile = useCallback(
    async (file: File) => {
      const validationError = validateFile(file);
      if (validationError) {
        setError(validationError);
        return;
      }

      setError(null);
      setIsUploading(true);
      setProgress(0);
      setActiveFileName(file.name);

      try {
        const created = await uploadLecture(file, {
          autoTranscribe,
          onProgress: (percent) => setProgress(percent),
        });
        setProgress(100);
        onUploaded(created);
      } catch (err) {
        const message =
          err instanceof ApiError || err instanceof Error
            ? err.message
            : "Upload failed. Please try again.";
        setError(message);
      } finally {
        setIsUploading(false);
        setActiveFileName(null);
        if (inputRef.current) {
          inputRef.current.value = "";
        }
      }
    },
    [autoTranscribe, onUploaded],
  );

  const onDrop = useCallback(
    (event: React.DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      setIsDragging(false);
      if (isUploading) return;
      const file = event.dataTransfer.files?.[0];
      if (file) {
        void handleFile(file);
      }
    },
    [handleFile, isUploading],
  );

  const onInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      void handleFile(file);
    }
  };

  return (
    <section
      aria-label="Upload lecture audio"
      className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            Upload lecture recording
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            Supported: {ALLOWED_EXTENSIONS.map((e) => e.toUpperCase()).join(", ")} · Max{" "}
            {MAX_UPLOAD_MB} MB
          </p>
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-zinc-600 select-none dark:text-zinc-300">
          <input
            type="checkbox"
            checked={autoTranscribe}
            disabled={isUploading}
            onChange={(e) => setAutoTranscribe(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-zinc-300 accent-zinc-900 dark:accent-zinc-100"
          />
          Transcribe immediately after upload
        </label>
      </div>

      <div
        role="button"
        tabIndex={0}
        onDragOver={(e) => {
          e.preventDefault();
          if (!isUploading) setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={onDrop}
        onClick={() => {
          if (!isUploading) inputRef.current?.click();
        }}
        onKeyDown={(e) => {
          if (!isUploading && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-9 text-center transition-colors ${
          isDragging
            ? "border-zinc-900 bg-zinc-50 dark:border-zinc-200 dark:bg-zinc-800/60"
            : "border-zinc-300 bg-zinc-50/60 hover:border-zinc-400 dark:border-zinc-700 dark:bg-zinc-950/40 dark:hover:border-zinc-600"
        } ${isUploading ? "cursor-wait opacity-80" : "cursor-pointer"}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".mp3,.wav,.m4a,.webm,audio/mpeg,audio/wav,audio/mp4,audio/x-m4a,audio/webm"
          onChange={onInputChange}
          disabled={isUploading}
          className="hidden"
          aria-label="Choose audio file"
        />

        {isUploading ? (
          <div className="w-full max-w-sm space-y-2.5">
            <p className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
              Uploading {activeFileName}…
            </p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div
                className="h-full rounded-full bg-zinc-900 transition-all duration-150 dark:bg-zinc-100"
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="font-mono text-xs text-zinc-500 dark:text-zinc-400">
              {progress}%
            </p>
          </div>
        ) : (
          <>
            <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
              Drag and drop an audio file here, or{" "}
              <span className="underline underline-offset-2">browse</span>
            </p>
            <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              Files are stored locally on your machine and transcribed with MLX Whisper.
            </p>
          </>
        )}
      </div>

      {error && (
        <p
          role="alert"
          className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700 dark:border-red-900/70 dark:bg-red-950/50 dark:text-red-300"
        >
          {error}
        </p>
      )}
    </section>
  );
}
