import { handle } from "../../../api/src/index";

export const onRequest = (ctx: { request: Request; env: any; waitUntil: (p: Promise<unknown>) => void }) => handle(ctx.request, ctx.env, undefined, (p) => ctx.waitUntil(p));
