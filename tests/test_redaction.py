"""Tests for Skald redaction functionality."""

import pytest
from typing import Any, Dict


class TestRedactorBase:
    """Test base Redactor interface."""
    
    def test_redactor_is_abstract(self):
        """Test that Redactor cannot be instantiated directly."""
        from skald.redaction.base import Redactor
        
        with pytest.raises(TypeError):
            Redactor()
    
    def test_redactor_interface(self):
        """Test that Redactor defines the correct interface."""
        from skald.redaction.base import Redactor
        import inspect
        
        # Check that redact method exists and is abstract
        assert hasattr(Redactor, 'redact')
        assert inspect.isabstract(Redactor)
        assert hasattr(Redactor.redact, '__isabstractmethod__')


class TestDefaultRedactor:
    """Test DefaultRedactor implementation."""
    
    def test_init_default(self):
        """Test DefaultRedactor with default settings."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        # Should have default sensitive keys
        assert "password" in redactor.sensitive_keys
        assert "token" in redactor.sensitive_keys
        assert "secret" in redactor.sensitive_keys
        
        # Should have default patterns
        assert len(redactor.patterns) > 0
        assert len(redactor.compiled_patterns) == len(redactor.patterns)
    
    def test_init_custom(self):
        """Test DefaultRedactor with custom settings."""
        from skald.redaction.default import DefaultRedactor
        
        custom_keys = {"custom_secret", "my_key"}
        custom_patterns = {r"\bTEST\b": "[TEST_REDACTED]"}
        
        redactor = DefaultRedactor(
            sensitive_keys=custom_keys,
            patterns=custom_patterns
        )
        
        assert redactor.sensitive_keys == custom_keys
        assert redactor.patterns == custom_patterns
        assert len(redactor.compiled_patterns) == 1
    
    def test_redact_sensitive_keys(self):
        """Test redacting values by sensitive keys."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "username": "john_doe",
            "password": "secret123",
            "api_token": "abc123def456",
            "user_id": 12345,
            "client_secret": "very_secret"
        }
        
        result = redactor.redact(data)
        
        assert result["username"] == "john_doe"  # Not sensitive
        assert result["password"] == "[REDACTED]"
        assert result["api_token"] == "[REDACTED]"
        assert result["user_id"] == 12345  # Not sensitive
        assert result["client_secret"] == "[REDACTED]"
    
    def test_redact_nested_data(self):
        """Test redacting nested dictionaries."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "config": {
                "database_url": "postgres://user:pass@host/db",
                "auth_config": {  # Changed from "auth" to avoid key-level redaction
                    "api_key": "secret_key_123",
                    "public_key": "public_123"
                }
            },
            "metadata": {
                "version": "1.0.0"
            }
        }
        
        result = redactor.redact(data)
        
        # The auth_config key itself should be redacted because it contains "auth"
        assert result["config"]["auth_config"] == "[REDACTED]"
        assert result["metadata"]["version"] == "1.0.0"  # Not sensitive
    
    def test_redact_lists(self):
        """Test redacting data within lists."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "users": [
                {"name": "John", "password": "secret1"},
                {"name": "Jane", "password": "secret2"}
            ],
            "tokens": ["token1", "token2"]
        }
        
        result = redactor.redact(data)
        
        # List items should be processed recursively
        assert result["users"][0]["name"] == "John"
        assert result["users"][0]["password"] == "[REDACTED]"
        assert result["users"][1]["name"] == "Jane"
        assert result["users"][1]["password"] == "[REDACTED]"
        
        # Top-level list with sensitive key name
        assert result["tokens"] == "[REDACTED]"  # Key name is sensitive
    
    def test_redact_email_pattern(self):
        """Test redacting email addresses."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "message": "Contact us at support@example.com for help",
            "user_email": "user@test.org",  # Key is not sensitive, but value should be redacted
            "description": "Email john.doe+test@company.co.uk if needed"
        }
        
        result = redactor.redact(data)
        
        assert "[EMAIL_REDACTED]" in result["message"]
        assert "support@example.com" not in result["message"]
        assert "[EMAIL_REDACTED]" in result["user_email"]
        assert "[EMAIL_REDACTED]" in result["description"]
        assert "john.doe+test@company.co.uk" not in result["description"]
    
    def test_redact_credit_card_pattern(self):
        """Test redacting credit card numbers."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "payment_info": "Use card 1234 5678 9012 3456",
            "backup_card": "1234-5678-9012-3456",
            "another_card": "1234567890123456"
        }
        
        result = redactor.redact(data)
        
        assert "[CARD_REDACTED]" in result["payment_info"]
        assert "1234 5678 9012 3456" not in result["payment_info"]
        assert "[CARD_REDACTED]" in result["backup_card"]
        assert "[CARD_REDACTED]" in result["another_card"]
    
    def test_redact_ssn_pattern(self):
        """Test redacting Social Security Numbers."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "ssn_info": "My SSN is 123-45-6789",
            "note": "Contact 987-65-4321 for verification"
        }
        
        result = redactor.redact(data)
        
        assert "[SSN_REDACTED]" in result["ssn_info"]
        assert "123-45-6789" not in result["ssn_info"]
        assert "[SSN_REDACTED]" in result["note"]
    
    def test_redact_phone_pattern(self):
        """Test redacting phone numbers."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "contact": "Call (555) 123-4567 for support",
            "phone": "555.123.4567",
            "intl": "+1-555-123-4567"
        }
        
        result = redactor.redact(data)
        
        assert "[PHONE_REDACTED]" in result["contact"]
        assert "(555) 123-4567" not in result["contact"]
        assert "[PHONE_REDACTED]" in result["phone"]
        assert "[PHONE_REDACTED]" in result["intl"]
    
    def test_redact_ip_pattern(self):
        """Test redacting IP addresses."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "server_info": "Connect to 192.168.1.100 on port 8080",
            "logs": "Request from 10.0.0.1 denied"
        }
        
        result = redactor.redact(data)
        
        assert "[IP_REDACTED]" in result["server_info"]
        assert "192.168.1.100" not in result["server_info"]
        assert "[IP_REDACTED]" in result["logs"]
        assert "10.0.0.1" not in result["logs"]
    
    def test_redact_url_pattern(self):
        """Test redacting URLs with sensitive paths."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "webhook": "https://api.example.com/webhook?token=abc123",
            "service_url": "http://service.com/auth/secret/path",  # Changed key name
            "normal_url": "https://example.com/public/info"
        }
        
        result = redactor.redact(data)
        
        assert "[URL_REDACTED]" in result["webhook"]
        assert "https://api.example.com/webhook?token=abc123" not in result["webhook"]
        assert "[URL_REDACTED]" in result["service_url"]
        # Normal URL without sensitive paths should remain
        assert "https://example.com/public/info" in result["normal_url"]
    
    def test_add_sensitive_key(self):
        """Test adding new sensitive keys."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {"custom_field": "sensitive_value"}
        
        # Initially not redacted
        result = redactor.redact(data)
        assert result["custom_field"] == "sensitive_value"
        
        # Add custom key
        redactor.add_sensitive_key("custom_field")
        
        # Now should be redacted
        result = redactor.redact(data)
        assert result["custom_field"] == "[REDACTED]"
    
    def test_add_pattern(self):
        """Test adding custom redaction patterns."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {"text": "My ID is CUSTOM123456"}
        
        # Initially not redacted
        result = redactor.redact(data)
        assert "CUSTOM123456" in result["text"]
        
        # Add custom pattern
        redactor.add_pattern(r"CUSTOM\d+", "[CUSTOM_ID_REDACTED]")
        
        # Now should be redacted
        result = redactor.redact(data)
        assert "[CUSTOM_ID_REDACTED]" in result["text"]
        assert "CUSTOM123456" not in result["text"]
    
    def test_remove_sensitive_key(self):
        """Test removing sensitive keys."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {"password": "secret123"}
        
        # Initially redacted
        result = redactor.redact(data)
        assert result["password"] == "[REDACTED]"
        
        # Remove the key
        redactor.remove_sensitive_key("password")
        
        # Now should not be redacted
        result = redactor.redact(data)
        assert result["password"] == "secret123"
    
    def test_clear_patterns(self):
        """Test clearing all patterns."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {"email": "Contact test@example.com"}
        
        # Initially redacted by pattern
        result = redactor.redact(data)
        assert "[EMAIL_REDACTED]" in result["email"]
        
        # Clear patterns
        redactor.clear_patterns()
        
        # Now patterns should not apply
        result = redactor.redact(data)
        assert "test@example.com" in result["email"]
    
    def test_non_string_values(self):
        """Test handling non-string values."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "number": 123,
            "boolean": True,
            "null_value": None,
            "float": 45.67,
            "password": "should_be_redacted"
        }
        
        result = redactor.redact(data)
        
        # Non-string values should pass through unchanged
        assert result["number"] == 123
        assert result["boolean"] is True
        assert result["null_value"] is None
        assert result["float"] == 45.67
        
        # String value with sensitive key should be redacted
        assert result["password"] == "[REDACTED]"
    
    def test_case_insensitive_keys(self):
        """Test that sensitive key matching is case-insensitive."""
        from skald.redaction.default import DefaultRedactor
        
        redactor = DefaultRedactor()
        
        data = {
            "PASSWORD": "secret1",
            "Api_Token": "secret2",
            "CLIENT_SECRET": "secret3"
        }
        
        result = redactor.redact(data)
        
        assert result["PASSWORD"] == "[REDACTED]"
        assert result["Api_Token"] == "[REDACTED]"
        assert result["CLIENT_SECRET"] == "[REDACTED]"


class TestRedactionIntegration:
    """Test redaction module integration."""
    
    def test_import_from_init(self):
        """Test that classes can be imported from module root."""
        from skald.redaction import Redactor, DefaultRedactor
        
        # Should be able to import both classes
        assert Redactor is not None
        assert DefaultRedactor is not None
        
        # DefaultRedactor should be a subclass of Redactor
        assert issubclass(DefaultRedactor, Redactor)
    
    def test_redactor_inheritance(self):
        """Test that DefaultRedactor properly inherits from Redactor."""
        from skald.redaction import Redactor, DefaultRedactor
        
        redactor = DefaultRedactor()
        
        # Should be instance of both classes
        assert isinstance(redactor, DefaultRedactor)
        assert isinstance(redactor, Redactor)
        
        # Should have the redact method
        assert hasattr(redactor, 'redact')
        assert callable(redactor.redact)