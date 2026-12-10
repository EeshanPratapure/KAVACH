"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export interface SelectOption {
  value: string;
  label: string;
}

interface SimpleSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  ariaLabel: string;
  id?: string;
  className?: string;
  disabled?: boolean;
  invalid?: boolean;
}

/** A labelled single-choice select built on the shadcn/Base UI Select. */
export function SimpleSelect({ value, onChange, options, placeholder, ariaLabel, id, className, disabled, invalid }: SimpleSelectProps) {
  return (
    <Select
      items={options}
      value={value || null}
      onValueChange={(v) => onChange(v == null ? "" : String(v))}
      disabled={disabled}
    >
      <SelectTrigger id={id} aria-label={ariaLabel} aria-invalid={invalid || undefined} className={cn("w-full min-w-0", className)}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {options.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
