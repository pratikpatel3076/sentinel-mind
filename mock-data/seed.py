import pymongo


def seed():
    client = pymongo.MongoClient("mongodb://localhost:27017")
    db = client["sentinelmind"]

    db.scores.drop()  # stress scores from the version before the emotion model
    db.results.drop()
    db.students.drop()

    students = [
        ("S001", "Arjun Mehta"),
        ("S002", "Priya Sharma"),
        ("S003", "Rahul Verma"),
        ("S004", "Sneha Patel"),
        ("S005", "Vikram Singh"),
        ("S006", "Ananya Gupta"),
        ("S007", "Rohit Nair"),
        ("S008", "Kavya Iyer"),
    ]

    # Names only. Results come from the model, so none are made up here.
    db.students.insert_many([{"student_id": sid, "name": name} for sid, name in students])

    print(f"Seeded {len(students)} students")


if __name__ == "__main__":
    seed()
