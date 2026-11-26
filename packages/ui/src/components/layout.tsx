import type { ComponentProps } from "react";
import { cn } from "../lib/utils";

/*
 * Layout primitives. They keep today's class names (`row`, `stack`, `card`) so moving a screen
 * onto them changes no pixel; their styling can later move here in one place.
 */
export function Row({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("row", className)} {...props} />;
}

export function Stack({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("stack", className)} {...props} />;
}

export function Panel({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("card", className)} {...props} />;
}
