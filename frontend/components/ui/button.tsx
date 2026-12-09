import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

// shadcn/ui-style button, restyled to the mockup's .btn and .btn.p
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1 rounded-lg border px-4 py-[9px] text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "border-line bg-white text-ink hover:bg-canvas",
        primary: "border-brand bg-brand text-white hover:bg-[#0d6961]",
        ghost: "border-transparent bg-transparent text-mute hover:text-ink",
        danger: "border-line bg-white text-bad hover:bg-badbg",
      },
      size: { default: "", sm: "px-2.5 py-1 text-xs" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export function Button({ className, variant, size, ...props }: ButtonProps) {
  return <button className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
