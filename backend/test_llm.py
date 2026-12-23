import asyncio

from app.core.config import get_settings
from app.services.llm.factory import build_llm_provider


async def main():
    provider = build_llm_provider(get_settings())

    response = await provider.generate(
        prompt="Explain RAM in exactly two sentences.",
        system_prompt="You are a concise educational assistant.",
    )

    print("Model:", response.model)
    print("Response:", response.content)
    print("Input tokens:", response.input_tokens)
    print("Output tokens:", response.output_tokens)


if __name__ == "__main__":
    asyncio.run(main())
