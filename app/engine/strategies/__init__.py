from . import jump_short

REGISTRY = {
    jump_short.NAME: {
        "title": jump_short.TITLE,
        "summary": jump_short.SUMMARY,
        "schema": jump_short.SCHEMA,
        "run_coin": jump_short.run_coin,
    },
}
