export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET" || url.pathname !== "/v1/forecast") return new Response("Not found", { status: 404 });
    return fetch(`https://api.open-meteo.com/v1/forecast${url.search}`, { cf: { cacheTtl: 600, cacheEverything: true } });
  },
};
