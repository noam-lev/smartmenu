"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";
import ParsedMenuEditor from "../../ParsedMenuEditor";
import { compressImagesForUpload } from "../../../lib/compressImage";
import { isImageFile, isPdfFile } from "../../../lib/menuFileUtils";
import { getPdfPageCount } from "../../../lib/pdfPageCount";
import {
  MAX_MENU_PARSE_IMAGES,
  parseMenuImages,
} from "../../../lib/superadminApi";
import type { StepProps } from "./types";

type ParsePhase = "idle" | "validating" | "converting" | "analyzing";

export default function StepMenuUpload({ state, onChange }: StepProps) {
  const [files, setFiles] = useState<File[]>([]);
  const [parsePhase, setParsePhase] = useState<ParsePhase>("idle");
  const [error, setError] = useState<string | null>(null);

  const parsing = parsePhase === "converting" || parsePhase === "analyzing";
  const validatingPdf = parsePhase === "validating";
  const isPdfUpload =
    files.length === 1 && files[0] !== undefined && isPdfFile(files[0]);
  const isMultiPage =
    isPdfUpload || files.length > 1;

  const menu = state.parsedMenu;

  const handleFileChange = (selected: FileList | null) => {
    void (async () => {
      const next = Array.from(selected ?? []);
      if (next.length === 0) {
        setFiles([]);
        setError(null);
        return;
      }

      const pdfFiles = next.filter(isPdfFile);
      const imageFiles = next.filter(isImageFile);

      if (pdfFiles.length > 0 && imageFiles.length > 0) {
        setError("Upload either one PDF or up to 7 images, not both.");
        return;
      }
      if (pdfFiles.length > 1) {
        setError("Only one PDF can be uploaded at a time.");
        return;
      }
      if (pdfFiles.length === 1) {
        setParsePhase("validating");
        setError(null);
        try {
          const pageCount = await getPdfPageCount(pdfFiles[0]);
          if (pageCount > MAX_MENU_PARSE_IMAGES) {
            setError(
              `This PDF has ${pageCount} pages. Maximum allowed is ${MAX_MENU_PARSE_IMAGES}. Please split the file or upload images instead.`,
            );
            setFiles([]);
            return;
          }
          setFiles([pdfFiles[0]]);
        } catch {
          setError(
            "Could not read PDF. The file may be corrupted or password-protected.",
          );
          setFiles([]);
        } finally {
          setParsePhase("idle");
        }
        return;
      }

      if (imageFiles.length > MAX_MENU_PARSE_IMAGES) {
        setError(
          `You can select up to ${MAX_MENU_PARSE_IMAGES} images at once.`,
        );
        setFiles(imageFiles.slice(0, MAX_MENU_PARSE_IMAGES));
        return;
      }

      const unsupported = next.filter((f) => !isImageFile(f));
      if (unsupported.length > 0) {
        setError("Only images or a single PDF are supported.");
        return;
      }

      setError(null);
      setFiles(imageFiles);
    })();
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
    setError(null);
  };

  const handleParse = async () => {
    if (files.length === 0) return;
    setError(null);
    setParsePhase(isPdfUpload ? "converting" : "analyzing");
    try {
      const toUpload = isPdfUpload
        ? files
        : await compressImagesForUpload(files);
      const parsed = await parseMenuImages(toUpload, {
        onUploadComplete: isPdfUpload
          ? () => setParsePhase("analyzing")
          : undefined,
      });
      onChange({ parsedMenu: parsed });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to parse menu.");
    } finally {
      setParsePhase("idle");
    }
  };

  return (
    <div className="space-y-5">
      <h2 className="text-lg font-semibold text-zinc-900">Menu Upload</h2>
      <p className="text-sm text-zinc-500">
        Upload one PDF (up to {MAX_MENU_PARSE_IMAGES} pages) or up to{" "}
        {MAX_MENU_PARSE_IMAGES} menu photos for AI parsing, then edit the
        results. You can also add categories and items manually.
      </p>

      {/* Upload section */}
      <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-zinc-700">
            Menu file
          </span>
          <input
            type="file"
            accept="image/*,.pdf,application/pdf"
            multiple
            onChange={(e) => handleFileChange(e.target.files)}
            disabled={validatingPdf || parsing}
            className="block w-full cursor-pointer rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2.5 text-sm text-zinc-700 file:mr-3 file:rounded-lg file:border-0 file:bg-zinc-900 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-white hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
          />
        </label>
        <button
          type="button"
          onClick={() => void handleParse()}
          disabled={files.length === 0 || parsing || validatingPdf}
          className="rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
        >
          {parsing ? "Analyzing…" : "Analyze Menu"}
        </button>
      </div>

      {files.length > 0 && (
        <ul className="space-y-1.5 rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2">
          {files.map((f, i) => (
            <li
              key={`${f.name}-${f.size}-${i}`}
              className="flex items-center justify-between gap-2 text-sm text-zinc-700"
            >
              <span className="truncate">
                {i + 1}. {f.name}
              </span>
              <button
                type="button"
                onClick={() => removeFile(i)}
                disabled={parsing}
                className="shrink-0 rounded p-1 text-zinc-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                aria-label={`Remove ${f.name}`}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {validatingPdf && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">
          Checking PDF…
        </div>
      )}

      {parsing && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">
          {parsePhase === "converting"
            ? "Converting PDF…"
            : isMultiPage
              ? "AI is carefully analyzing all pages, this may take up to a minute…"
              : "AI is analyzing and translating the menu…"}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Editable preview */}
      {menu && (
        <ParsedMenuEditor
          menu={menu}
          onChange={(next) => onChange({ parsedMenu: next })}
        />
      )}

      {!menu && !parsing && !validatingPdf && (
        <p className="text-center text-sm text-zinc-400 py-6">
          Upload and analyze a menu PDF or photos to get started, or add
          categories manually after analyzing.
        </p>
      )}
    </div>
  );
}
