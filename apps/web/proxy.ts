import { NextResponse } from "next/server";
import { clerkMiddleware } from "@clerk/nextjs/server";

export default clerkMiddleware(
  async (auth,request) => {
    const { pathname,search }=request.nextUrl;
    if(pathname.startsWith("/auth/")||pathname.startsWith("/__clerk/"))return;
    if(!(await auth()).userId){
      const login=new URL("/auth/login",request.url);
      login.searchParams.set("next",pathname+search);
      return NextResponse.redirect(login);
    }
  },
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
    "/admin/:path*",
    "/profile-setup",
    "/dashboard",
    "/jobs/:path*",
    "/resumes",
    "/resumes/:path*",
    "/applications",
    "/applications/:path*",
    "/settings/:path*",
    "/email-intelligence",
    "/email-intelligence/:path*",
    "/responses",
    "/responses/:path*",
    "/tracker",
    "/tracker/:path*",
    "/interviews",
    "/interviews/:path*",
    "/calendar",
    "/calendar/:path*",
    "/notifications",
    "/notifications/:path*",
    "/job-alerts",
    "/job-alerts/:path*",
    "/follow-ups",
    "/follow-ups/:path*",
    "/analytics",
    "/analytics/:path*",
    "/__clerk/:path*",
  ],
};
