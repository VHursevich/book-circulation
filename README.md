# Book circulation

A loan due on January 30 and returned on February 2 contributes one overdue day to January and two to February. Counting the whole loan in the return month would hide that split.

`overdue.sql` expands a reporting window one **month** at a time. Dates are ISO calendar dates. Days after the due date through the day of return count, capped at the report date. Missing return dates mean the book is still on loan.

Run `python3 check.py` to print the month and overdue book-days for the leap-year fixture. See [sample.sql](sample.sql) for the schema. Set the report start to the first of a month. Use a single report row.
