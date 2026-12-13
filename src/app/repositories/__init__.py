def validate_user_id(user_id: int) -> None:
    if type(user_id) is not int or user_id < 1:
        raise ValueError("An authenticated user ID is required.")
