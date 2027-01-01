"use client";

import { Loader2, LogOut } from "lucide-react";
import { useFormStatus } from "react-dom";

import { signOutAction } from "@/lib/auth-actions";

interface LogoutButtonProps {
  className?: string;
  dataFrame?: boolean;
  label?: string;
  pendingLabel?: string;
}

function LogoutSubmitButton({
  className,
  dataFrame,
  label,
  pendingLabel,
}: Required<Pick<LogoutButtonProps, "label" | "pendingLabel">> &
  Pick<LogoutButtonProps, "className" | "dataFrame">) {
  const { pending } = useFormStatus();

  return (
    <button
      type="submit"
      disabled={pending}
      aria-label={label}
      data-frame={dataFrame ? "" : undefined}
      className={`inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-full border border-[color-mix(in_srgb,var(--ink)_24%,transparent)] bg-transparent font-medium leading-none whitespace-nowrap text-[var(--ink)] transition-colors hover:border-[color-mix(in_srgb,var(--error-ink)_45%,transparent)] hover:bg-[color-mix(in_srgb,var(--error-ink)_8%,transparent)] hover:text-[var(--error-ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] disabled:cursor-not-allowed disabled:opacity-60 ${
        className ?? "px-3 py-1.5 text-xs"
      }`}
    >
      {pending ? (
        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
      ) : (
        <LogOut className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      )}
      <span>{pending ? pendingLabel : label}</span>
    </button>
  );
}

export function LogoutButton({
  className,
  dataFrame,
  label = "Log out",
  pendingLabel = "Logging out...",
}: LogoutButtonProps) {
  return (
    <form action={signOutAction} className="inline-flex">
      <LogoutSubmitButton
        className={className}
        dataFrame={dataFrame}
        label={label}
        pendingLabel={pendingLabel}
      />
    </form>
  );
}
