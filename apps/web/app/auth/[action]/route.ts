import { candidateReturn } from "@/config/workspaces";
import { createClerkAuth } from "@hiristai/auth";
import { NextResponse } from "next/server";

export async function GET(
  request: Request,
  context: RouteContext<"/auth/[action]">,
) {
  const { action } = await context.params;
  if (action !== "login" && action !== "signup") {
    return new Response(null, { status: 404 });
  }
  const links = createClerkAuth({
    accountPortalOrigin: process.env.CLERK_ACCOUNT_PORTAL_ORIGIN!,
    returnUrl: new URL(
      action === "login" ? candidateReturn(new URL(request.url).searchParams.get("next")) : "/profile-setup",
      process.env.APP_ORIGIN!,
    ).href,
  });
  const response = NextResponse.redirect(
    action === "login" ? links.signInUrl : links.signUpUrl,
  );
  response.headers.set("Cache-Control", "no-store");
  return response;
}
