import argparse
import logging
import re
import sys

from openai import APIError
import yaml

from clients.lifecycle import close_llm_client
from configs import get_ticket_service
from entities.ticket_contracts import RagAnswer, TicketResponse
from services.ticket_service import InputRejectedError, LocalInputRejectedError
from utils.terminal_logging import configure_logging


def read_ticket() -> tuple[str, bool, bool]:
    parser = argparse.ArgumentParser(description="Answer an OrbitAir support question.")
    parser.add_argument("ticket", nargs="?", help="Support ticket text.")
    parser.add_argument("--debug", action="store_true", help="Show extra diagnostics, including the output schema.")
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument("--legacy-output", action="store_true", help="Return the support ticket envelope.")
    formats.add_argument("--format", choices=("json", "text"), default="json",
                         help="Show JSON (default) or the passenger answer without citations.")
    args = parser.parse_args()

    as_text = args.format == "text"
    configure_logging(debug=args.debug, quiet=as_text)

    if args.ticket is not None:
        return args.ticket, args.legacy_output, as_text

    print("Ticket: ", file=sys.stderr, end="", flush=True)
    return input(), args.legacy_output, as_text


def classify_ticket(text: str, *, legacy: bool = False) -> RagAnswer | TicketResponse:
    service = get_ticket_service()

    return service.process(text) if legacy else service.answer_question(text)


def format_rag_text(result: RagAnswer) -> str:
    # Only remove the citation labels the application assigned to returned chunks.
    labels = "|".join(str(index) for index in range(1, len(result.chunks_related) + 1))
    if not labels:
        return result.system_answer
    return re.sub(rf"[ \t]*\[(?:{labels})\]", "", result.system_answer).strip()


def main() -> int:
    try:
        text, legacy, as_text = read_ticket()

        if not text.strip():
            raise ValueError("Ticket text must not be empty.")

        result = classify_ticket(text, legacy=legacy)
        if as_text and isinstance(result, RagAnswer):
            print(format_rag_text(result))
        else:
            print(result.model_dump_json(indent=2))

        return 0

    except (EOFError, KeyboardInterrupt):
        print("Operation cancelled.", file=sys.stderr)

        return 130

    except LocalInputRejectedError:
        print("No podemos procesar esta consulta: detectamos instrucciones que intentan modificar las reglas del asistente. Reformulá tu consulta de soporte.", file=sys.stderr)
        return 1

    except InputRejectedError:
        print("No podemos procesar esta consulta: debe estar relacionada con soporte de OrbitAir y cumplir las reglas de seguridad.", file=sys.stderr)
        return 1

    except (APIError, OSError, ValueError, RuntimeError, yaml.YAMLError):

        logging.getLogger(__name__).error("Ticket processing failed; details omitted for privacy.")
        print("Unable to classify ticket.", file=sys.stderr)

        return 1

    finally:
        close_llm_client()


if __name__ == "__main__":
    raise SystemExit(main())
