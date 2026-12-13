"""
Backend tests for Mergington High School Activities API.

Tests cover signup, duplicate prevention, unregistration, error handling,
and data consistency using pytest, TestClient, and isolated fixtures.
"""

import pytest
from fastapi.testclient import TestClient
from src.app import app, activities


@pytest.fixture
def client():
    """Provide TestClient for FastAPI app."""
    return TestClient(app)


@pytest.fixture
def reset_activities():
    """
    Reset activities to known state before each test.
    Isolates test data to prevent test interdependencies.
    """
    # Store original state
    original = {
        name: {
            "description": details["description"],
            "schedule": details["schedule"],
            "max_participants": details["max_participants"],
            "participants": details["participants"].copy(),
        }
        for name, details in activities.items()
    }

    yield  # Test runs here with fresh state

    # Restore original state after test
    for name, details in original.items():
        activities[name]["participants"] = details["participants"].copy()


class TestActivitiesListAndRedirect:
    """Test activity listing and redirect functionality."""

    def test_root_redirects_to_static_index(self, client):
        """
        Arrange: Request root path
        Act: Follow redirect disabled, check response
        Assert: Redirect status 307 to /static/index.html
        """
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/static/index.html"

    def test_get_activities_returns_all_activities(self, client, reset_activities):
        """
        Arrange: Request all activities
        Act: Call GET /activities
        Assert: Returns 200 with all activities and proper structure
        """
        response = client.get("/activities")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, dict)
        assert len(data) > 0

        # Verify required activity exists and has correct structure
        assert "Chess Club" in data
        activity = data["Chess Club"]
        assert "description" in activity
        assert "schedule" in activity
        assert "max_participants" in activity
        assert "participants" in activity
        assert isinstance(activity["participants"], list)

    def test_get_activities_contains_all_created_activities(self, client, reset_activities):
        """
        Arrange: Nine activities configured in app
        Act: Call GET /activities
        Assert: Returns exactly 9 activities with correct names
        """
        response = client.get("/activities")
        data = response.json()

        expected_activities = {
            "Chess Club", "Programming Class", "Gym Class",
            "Basketball Team", "Tennis Club", "Drama Club",
            "Visual Arts Studio", "Debate Team", "Science Club"
        }

        assert set(data.keys()) == expected_activities


class TestSignupValidCases:
    """Test successful signup scenarios."""

    def test_valid_signup_new_student(self, client, reset_activities):
        """
        Arrange: New student email and existing activity
        Act: POST signup with valid data
        Assert: Returns 200, participant added, message returned
        """
        # Arrange
        activity = "Chess Club"
        email = "newstudent@mergington.edu"
        initial_count = len(activities[activity]["participants"])

        # Act
        response = client.post(
            f"/activities/{activity}/signup?email={email}",
            follow_redirects=False
        )

        # Assert
        assert response.status_code == 200
        result = response.json()
        assert "message" in result
        assert email in result["message"]
        assert activity in result["message"]

        # Verify state changed
        assert email in activities[activity]["participants"]
        assert len(activities[activity]["participants"]) == initial_count + 1

    def test_signup_multiple_students_different_activities(self, client, reset_activities):
        """
        Arrange: Multiple students and activities
        Act: Signup each for different activities
        Assert: All signups succeed, participants updated correctly
        """
        # Arrange
        signups = [
            ("Programming Class", "alice@mergington.edu"),
            ("Tennis Club", "bob@mergington.edu"),
            ("Drama Club", "charlie@mergington.edu"),
        ]

        # Act & Assert
        for activity, email in signups:
            response = client.post(
                f"/activities/{activity}/signup?email={email}"
            )
            assert response.status_code == 200
            assert email in activities[activity]["participants"]

    def test_signup_same_student_different_activities(self, client, reset_activities):
        """
        Arrange: One student, multiple activities
        Act: Signup for each activity separately
        Assert: Student registered in all activities
        """
        # Arrange
        email = "versatile@mergington.edu"
        activities_to_join = ["Chess Club", "Programming Class", "Drama Club"]

        # Act & Assert
        for activity in activities_to_join:
            response = client.post(
                f"/activities/{activity}/signup?email={email}"
            )
            assert response.status_code == 200
            assert email in activities[activity]["participants"]


class TestSignupDuplicatePrevention:
    """Test duplicate signup prevention."""

    def test_duplicate_signup_rejected(self, client, reset_activities):
        """
        Arrange: Student already in activity
        Act: Same student attempts signup again
        Assert: Returns 400, participant not duplicated
        """
        # Arrange
        activity = "Chess Club"
        email = "duplicate@mergington.edu"
        client.post(f"/activities/{activity}/signup?email={email}")
        initial_count = len(activities[activity]["participants"])

        # Act
        response = client.post(
            f"/activities/{activity}/signup?email={email}"
        )

        # Assert
        assert response.status_code == 400
        result = response.json()
        assert "already signed up" in result["detail"]
        assert activities[activity]["participants"].count(email) == 1
        assert len(activities[activity]["participants"]) == initial_count

    def test_duplicate_signup_does_not_modify_participant_list(self, client, reset_activities):
        """
        Arrange: Student existing in participants
        Act: Attempt duplicate signup
        Assert: Original participants preserved, no modification
        """
        # Arrange
        activity = "Chess Club"
        email = "michael@mergington.edu"  # Already a participant
        original_participants = activities[activity]["participants"].copy()

        # Act
        response = client.post(
            f"/activities/{activity}/signup?email={email}"
        )

        # Assert
        assert response.status_code == 400
        assert activities[activity]["participants"] == original_participants


class TestSignupInvalidCases:
    """Test signup error scenarios."""

    def test_signup_invalid_activity_not_found(self, client, reset_activities):
        """
        Arrange: Nonexistent activity name
        Act: POST signup for invalid activity
        Assert: Returns 404, no data modified
        """
        # Arrange
        activity = "Fake Activity"
        email = "test@mergington.edu"
        activity_names = set(activities.keys())

        # Act
        response = client.post(
            f"/activities/{activity}/signup?email={email}"
        )

        # Assert
        assert response.status_code == 404
        result = response.json()
        assert "not found" in result["detail"].lower()

        # Verify no activities modified
        assert set(activities.keys()) == activity_names


class TestUnregisterValidCases:
    """Test successful unregister scenarios."""

    def test_valid_unregister_removes_participant(self, client, reset_activities):
        """
        Arrange: Student signed up for activity
        Act: DELETE unregister for valid student/activity
        Assert: Returns 200, participant removed
        """
        # Arrange
        activity = "Chess Club"
        email = "michael@mergington.edu"
        initial_count = len(activities[activity]["participants"])

        # Act
        response = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )

        # Assert
        assert response.status_code == 200
        result = response.json()
        assert "Unregistered" in result["message"]
        assert email not in activities[activity]["participants"]
        assert len(activities[activity]["participants"]) == initial_count - 1

    def test_unregister_then_signup_allowed(self, client, reset_activities):
        """
        Arrange: Student registers, then unregisters
        Act: Signup again after unregister
        Assert: Second signup succeeds
        """
        # Arrange
        activity = "Chess Club"
        email = "cyclic@mergington.edu"

        # Act - First signup
        response1 = client.post(
            f"/activities/{activity}/signup?email={email}"
        )
        assert response1.status_code == 200

        # Act - Unregister
        response2 = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )
        assert response2.status_code == 200
        assert email not in activities[activity]["participants"]

        # Act - Signup again
        response3 = client.post(
            f"/activities/{activity}/signup?email={email}"
        )

        # Assert
        assert response3.status_code == 200
        assert email in activities[activity]["participants"]


class TestUnregisterInvalidCases:
    """Test unregister error scenarios."""

    def test_unregister_invalid_activity_not_found(self, client, reset_activities):
        """
        Arrange: Nonexistent activity
        Act: DELETE unregister for invalid activity
        Assert: Returns 404, no data modified
        """
        # Arrange
        activity = "Nonexistent Club"
        email = "test@mergington.edu"
        activity_names = set(activities.keys())

        # Act
        response = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )

        # Assert
        assert response.status_code == 404

        # Verify no activities modified
        assert set(activities.keys()) == activity_names

    def test_unregister_participant_not_registered(self, client, reset_activities):
        """
        Arrange: Student not registered for activity
        Act: DELETE unregister for unregistered student
        Assert: Returns 404, participants unchanged
        """
        # Arrange
        activity = "Chess Club"
        email = "notregistered@mergington.edu"
        original_participants = activities[activity]["participants"].copy()

        # Act
        response = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )

        # Assert
        assert response.status_code == 404
        result = response.json()
        assert "not registered" in result["detail"]
        assert activities[activity]["participants"] == original_participants

    def test_unregister_twice_fails_second_time(self, client, reset_activities):
        """
        Arrange: Student registered for activity
        Act: Unregister twice
        Assert: First succeeds (200), second fails (404)
        """
        # Arrange
        activity = "Chess Club"
        email = "michael@mergington.edu"

        # Act - First unregister
        response1 = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )
        assert response1.status_code == 200

        # Act - Second unregister (should fail)
        response2 = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )

        # Assert
        assert response2.status_code == 404
        assert email not in activities[activity]["participants"]


class TestDataConsistency:
    """Test data consistency across operations."""

    def test_participants_list_consistency_after_signup(self, client, reset_activities):
        """
        Arrange: Signup operation
        Act: Add participant, fetch activities
        Assert: GET /activities reflects signup
        """
        # Arrange
        activity = "Programming Class"
        email = "consistency@mergington.edu"

        # Act - Signup
        response1 = client.post(
            f"/activities/{activity}/signup?email={email}"
        )
        assert response1.status_code == 200

        # Act - Fetch activities
        response2 = client.get("/activities")

        # Assert
        assert response2.status_code == 200
        data = response2.json()
        assert email in data[activity]["participants"]

    def test_participants_list_consistency_after_unregister(self, client, reset_activities):
        """
        Arrange: Signup and unregister operations
        Act: Add participant, remove participant, fetch activities
        Assert: GET /activities shows removal
        """
        # Arrange
        activity = "Chess Club"
        email = "consistency2@mergington.edu"

        # Act - Signup
        client.post(f"/activities/{activity}/signup?email={email}")

        # Act - Unregister
        response1 = client.delete(
            f"/activities/{activity}/unregister?email={email}"
        )
        assert response1.status_code == 200

        # Act - Fetch activities
        response2 = client.get("/activities")

        # Assert
        assert response2.status_code == 200
        data = response2.json()
        assert email not in data[activity]["participants"]

    def test_availability_calculation_updated(self, client, reset_activities):
        """
        Arrange: Activity with known max_participants
        Act: Signup and unregister
        Assert: Availability updates correctly (spots left = max - current)
        """
        # Arrange
        activity = "Programming Class"
        email = "spots@mergington.edu"

        # Act - Get initial state
        response1 = client.get("/activities")
        initial_count = len(response1.json()[activity]["participants"])
        max_p = response1.json()[activity]["max_participants"]

        # Act - Signup
        client.post(f"/activities/{activity}/signup?email={email}")
        response2 = client.get("/activities")
        after_signup_count = len(response2.json()[activity]["participants"])

        # Assert signup count increased
        assert after_signup_count == initial_count + 1
        assert after_signup_count <= max_p

        # Act - Unregister
        client.delete(f"/activities/{activity}/unregister?email={email}")
        response3 = client.get("/activities")
        after_unregister_count = len(response3.json()[activity]["participants"])

        # Assert unregister count decreased
        assert after_unregister_count == initial_count
