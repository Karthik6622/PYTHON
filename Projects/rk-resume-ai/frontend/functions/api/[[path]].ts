import { handle } from "../../../api/src/index";

export const onRequest = (ctx: { request: Request; env: any }) => handle(ctx.request, ctx.env);
