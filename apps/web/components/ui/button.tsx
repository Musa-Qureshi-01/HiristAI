import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[var(--btn-radius)] font-medium transition-all duration-150 ease-out disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default:
          "bg-primary text-primary-foreground hover:bg-primary-hover shadow-[var(--shadow-xs)]",
        primary:
          "bg-primary text-primary-foreground hover:bg-primary-hover shadow-[var(--shadow-xs)]",
        accent:
          "bg-accent text-accent-foreground hover:bg-accent-hover shadow-[var(--shadow-xs)]",
        outline:
          "border border-border-strong bg-surface text-foreground hover:bg-surface-subtle",
        ghost: "text-foreground hover:bg-muted",
        destructive:
          "bg-destructive text-white hover:opacity-90 shadow-[var(--shadow-xs)]",
      },
      size: {
        sm: "min-h-9 px-3.5 py-1.5 text-sm",
        md: "min-h-11 px-4 py-2.5 text-[15px]",
        lg: "min-h-12 px-5 py-3 text-base",
        icon: "size-10 p-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { buttonVariants };
