"""Write a file of made-up people to try a large load by hand.

uv run python -m tests.imports.make_people 20000 > people_20000.csv
"""

import sys

SURNAMES = ("Gómez", "Pérez", "Sosa", "Luna", "Ríos", "Paz", "Vera", "Molina", "Castro", "Núñez")
NAMES = ("Ana", "Juan", "Marta", "Luis", "Rosa", "Hugo", "Elsa", "Raúl", "Inés", "Omar")
# No document of the demo is this high.
FIRST_DNI = 60_000_000


def people_csv(count: int) -> str:
    lines = ["Apellido;Nombre;DNI;Fecha de nacimiento;Teléfono;Domicilio;Barrio"]
    for number in range(count):
        lines.append(
            f"{SURNAMES[number % 10]};{NAMES[number // 10 % 10]} {number};{FIRST_DNI + number};"
            f"{number % 28 + 1:02}/{number % 12 + 1:02}/{1940 + number % 70};"
            f"3472 {number:06};Calle {number % 60} {number % 900};Centro"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.write(people_csv(int(sys.argv[1])))
