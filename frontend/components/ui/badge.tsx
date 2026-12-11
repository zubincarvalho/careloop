import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

// The mockup's .chip classes
const badgeVariants = cva("inline-block rounded-full px-[9px] py-[3px] text-xs font-semibold", {
  variants: {
    tone: {
      ok: "bg-okbg text-ok",
      warn: "bg-warnbg text-warn",
      bad: "bg-badbg text-bad",
      medication: "bg-[#e0e7ff] text-[#3730a3]",
      test: "bg-[#fce7f3] text-[#9d174d]",
      referral: "bg-[#ede9fe] text-[#5b21b6]",
      follow_up: "bg-[#dcfce7] text-[#166534]",
      warning_sign: "bg-[#fee2e2] text-[#991b1b]",
      procedure: "bg-[#e0f2fe] text-[#075985]",
      instruction: "bg-[#fef3c7] text-[#92400e]",
      neutral: "bg-line text-ink",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
