export default {
  async fetch(request, env) {
    try {
      const source = new URL(request.url);
      if (!source.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);
      const target = new URL(env.ORIGIN);
      if (target.protocol !== "https:" || !target.hostname.endsWith(".trycloudflare.com")) throw new Error("Tunnel origin is not configured");
      target.pathname = source.pathname;
      target.search = source.search;
      if (!["GET", "HEAD"].includes(request.method) && request.headers.has("Origin") &&
          request.headers.get("Origin") !== source.origin) {
        return Response.json({error: "请求来源校验失败"}, {status: 403});
      }
      const headers = new Headers(request.headers);
      headers.delete("Host");
      headers.set("X-Forwarded-Host", source.host);
      headers.set("X-Forwarded-Proto", "https");
      const upstream = await fetch(target, {
        method: request.method, headers,
        body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
        redirect: "manual",
      });
      const response = new Response(upstream.body, upstream);
      const cookie = response.headers.get("Set-Cookie");
      if (cookie && !/;\s*secure(?:;|$)/i.test(cookie)) response.headers.set("Set-Cookie", cookie + "; Secure");
      response.headers.set("X-MetroFlow-Hosting", "Cloudflare Tunnel");
      return response;
    } catch (error) {
      console.error(JSON.stringify({event: "origin_unavailable", message: error.message}));
      if (new URL(request.url).pathname.startsWith("/api/")) {
        return Response.json({error: "演示服务暂时离线，请联系项目负责人启动服务。"}, {status: 503});
      }
      return new Response("演示服务暂时离线，请联系项目负责人启动服务。", {
        status: 503, headers: {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
      });
    }
  },
};
