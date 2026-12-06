import { clerkMiddleware } from "@clerk/nextjs/server";

export default clerkMiddleware(
  () => undefined,
  () => {
    if (
      !process.env.CLERK_SECRET_KEY ||
      !process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ||
      !process.env.APP_ORIGIN
    ) {
      throw new Error(
        "Configure the existing Clerk application and APP_ORIGIN before using authentication.",
      );
    }
    return { authorizedParties: [new URL(process.env.APP_ORIGIN).origin] };
  },
);

export const config = {
  matcher: [
    "/auth/:path*",
    "/profile-setup",
    "/dashboard",
    "/jobs/:path*",
    "/resumes",
    "/resumes/:path*",
    "/applications",
    "/applications/:path*",
    "/__clerk/:path*",
  ],
};
