from livekit.agents import AgentServer, JobContext, cli


server = AgentServer()


@server.rtc_session() #Real-Time Communication.
async def entrypoint(ctx: JobContext) -> None:
    print(f"Job received for room: {ctx.room.name}")

    await ctx.connect()

    print(f"Agent connected to room: {ctx.room.name}")


if __name__ == "__main__":
    cli.run_app(server)
