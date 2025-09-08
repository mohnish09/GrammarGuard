import requests
import sys
import json
import time
from datetime import datetime

class GrammarGuardAPITester:
    def __init__(self, base_url="https://grammar-guard.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.session_id = None
        self.tests_run = 0
        self.tests_passed = 0

    def run_test(self, name, method, endpoint, expected_status, data=None, timeout=30):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}" if endpoint else self.api_url
        headers = {'Content-Type': 'application/json'}

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=timeout)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=timeout)

            print(f"   Response Status: {response.status_code}")
            
            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    response_data = response.json()
                    print(f"   Response: {json.dumps(response_data, indent=2)}")
                    return True, response_data
                except:
                    return True, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   Error Response: {json.dumps(error_data, indent=2)}")
                except:
                    print(f"   Error Text: {response.text}")
                return False, {}

        except requests.exceptions.Timeout:
            print(f"❌ Failed - Request timed out after {timeout} seconds")
            return False, {}
        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_root_endpoint(self):
        """Test the root API endpoint"""
        success, response = self.run_test(
            "Root API Endpoint",
            "GET",
            "",
            200
        )
        return success

    def test_start_session(self):
        """Test starting a grammar checking session"""
        success, response = self.run_test(
            "Start Grammar Session",
            "POST",
            "grammar/start-session",
            200
        )
        if success and 'session_id' in response:
            self.session_id = response['session_id']
            print(f"   Session ID: {self.session_id}")
            return True
        return False

    def test_session_status(self):
        """Test getting session status"""
        if not self.session_id:
            print("❌ No session ID available for status test")
            return False
            
        success, response = self.run_test(
            "Get Session Status",
            "GET",
            f"grammar/session/{self.session_id}/status",
            200
        )
        
        if success:
            expected_fields = ['session_id', 'is_active', 'error_count', 'checks_performed']
            for field in expected_fields:
                if field not in response:
                    print(f"❌ Missing field in response: {field}")
                    return False
            print(f"   Session Active: {response.get('is_active')}")
            print(f"   Error Count: {response.get('error_count')}")
            print(f"   Checks Performed: {response.get('checks_performed')}")
        
        return success

    def test_grammar_check_no_errors(self):
        """Test grammar checking with correct text"""
        if not self.session_id:
            print("❌ No session ID available for grammar check test")
            return False
            
        test_text = "This is a perfectly written sentence with no grammar mistakes."
        
        success, response = self.run_test(
            "Grammar Check - No Errors",
            "POST",
            "grammar/check",
            200,
            data={
                "text": test_text,
                "session_id": self.session_id
            },
            timeout=60  # Longer timeout for LLM processing
        )
        
        if success:
            expected_fields = ['id', 'session_id', 'text', 'has_errors', 'errors', 'timestamp']
            for field in expected_fields:
                if field not in response:
                    print(f"❌ Missing field in response: {field}")
                    return False
            print(f"   Has Errors: {response.get('has_errors')}")
            print(f"   Error Count: {len(response.get('errors', []))}")
        
        return success

    def test_grammar_check_with_errors(self):
        """Test grammar checking with intentional errors"""
        if not self.session_id:
            print("❌ No session ID available for grammar check test")
            return False
            
        test_text = "This are a test sentence with wrong grammar and spelling mistaks."
        
        success, response = self.run_test(
            "Grammar Check - With Errors",
            "POST",
            "grammar/check",
            200,
            data={
                "text": test_text,
                "session_id": self.session_id
            },
            timeout=60  # Longer timeout for LLM processing
        )
        
        if success:
            print(f"   Has Errors: {response.get('has_errors')}")
            print(f"   Error Count: {len(response.get('errors', []))}")
            if response.get('screenshot_base64'):
                print(f"   Screenshot Generated: Yes (length: {len(response['screenshot_base64'])} chars)")
            else:
                print(f"   Screenshot Generated: No")
                
            # Check error structure
            errors = response.get('errors', [])
            for i, error in enumerate(errors):
                print(f"   Error {i+1}: {error.get('type')} - '{error.get('text')}' -> '{error.get('correction')}'")
        
        return success

    def test_session_history(self):
        """Test getting session history"""
        if not self.session_id:
            print("❌ No session ID available for history test")
            return False
            
        success, response = self.run_test(
            "Get Session History",
            "GET",
            f"grammar/session/{self.session_id}/history",
            200
        )
        
        if success:
            history = response.get('history', [])
            print(f"   History Items: {len(history)}")
            for i, item in enumerate(history[:2]):  # Show first 2 items
                print(f"   Item {i+1}: {item.get('has_errors')} errors, timestamp: {item.get('timestamp')}")
        
        return success

    def test_stop_session(self):
        """Test stopping a grammar checking session"""
        if not self.session_id:
            print("❌ No session ID available for stop test")
            return False
            
        success, response = self.run_test(
            "Stop Grammar Session",
            "POST",
            f"grammar/stop-session/{self.session_id}",
            200
        )
        
        if success:
            print(f"   Session Status: {response.get('status')}")
        
        return success

    def test_invalid_session_operations(self):
        """Test operations with invalid session ID"""
        fake_session_id = "invalid-session-id-12345"
        
        # Test status with invalid session
        success1, _ = self.run_test(
            "Invalid Session Status",
            "GET",
            f"grammar/session/{fake_session_id}/status",
            404
        )
        
        # Test grammar check with invalid session
        success2, _ = self.run_test(
            "Grammar Check Invalid Session",
            "POST",
            "grammar/check",
            404,
            data={
                "text": "Test text",
                "session_id": fake_session_id
            }
        )
        
        # Test stop with invalid session
        success3, _ = self.run_test(
            "Stop Invalid Session",
            "POST",
            f"grammar/stop-session/{fake_session_id}",
            404
        )
        
        return success1 and success2 and success3

    def test_empty_text_grammar_check(self):
        """Test grammar check with empty text"""
        if not self.session_id:
            # Start a new session for this test
            if not self.test_start_session():
                return False
                
        success, _ = self.run_test(
            "Grammar Check Empty Text",
            "POST",
            "grammar/check",
            400,
            data={
                "text": "",
                "session_id": self.session_id
            }
        )
        
        return success

def main():
    print("🚀 Starting Grammar Guard API Tests")
    print("=" * 50)
    
    # Setup
    tester = GrammarGuardAPITester()
    
    # Run all tests
    test_results = []
    
    # Basic API tests
    test_results.append(("Root Endpoint", tester.test_root_endpoint()))
    
    # Session management tests
    test_results.append(("Start Session", tester.test_start_session()))
    test_results.append(("Session Status", tester.test_session_status()))
    
    # Grammar checking tests
    test_results.append(("Grammar Check - No Errors", tester.test_grammar_check_no_errors()))
    
    # Wait a bit before next test to avoid rate limiting
    print("\n⏳ Waiting 3 seconds before next test...")
    time.sleep(3)
    
    test_results.append(("Grammar Check - With Errors", tester.test_grammar_check_with_errors()))
    
    # History and session management
    test_results.append(("Session History", tester.test_session_history()))
    test_results.append(("Stop Session", tester.test_stop_session()))
    
    # Error handling tests
    test_results.append(("Invalid Session Operations", tester.test_invalid_session_operations()))
    test_results.append(("Empty Text Check", tester.test_empty_text_grammar_check()))
    
    # Print final results
    print("\n" + "=" * 50)
    print("📊 FINAL TEST RESULTS")
    print("=" * 50)
    
    for test_name, result in test_results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {test_name}")
    
    passed = sum(1 for _, result in test_results if result)
    total = len(test_results)
    
    print(f"\n📈 Overall Results: {passed}/{total} tests passed")
    print(f"🎯 Success Rate: {(passed/total)*100:.1f}%")
    
    if passed == total:
        print("🎉 All tests passed! API is working correctly.")
        return 0
    else:
        print("⚠️  Some tests failed. Please check the API implementation.")
        return 1

if __name__ == "__main__":
    sys.exit(main())