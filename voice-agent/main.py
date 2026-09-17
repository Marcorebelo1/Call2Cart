import asyncio


async def main() -> None:
    print("Mechanicall voice agent started.")

    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())